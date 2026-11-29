"""Model the photographed rear screen of Old Building's Final Sale installation."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_old_fanlight289 import (
    ARTWORK,
    BASE,
    BASE_SHA,
    COLLECTION,
    NATIVE,
    PANE,
    UP,
    append_saved,
    geometry_tree,
    inset,
    pane_outline,
    world,
)
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

OUT = NATIVE / "old-fanlight-backing"
NAME = "OLD_Houghton_Final_Sale_rear_screen"
MATERIAL = NAME + "_grey"
RECESS = 0.028
EDGE_CLEARANCE = 0.006


def rear_artwork_depth(outward):
    artwork = [bpy.data.objects[name] for name in ARTWORK]
    return min(
        (obj.matrix_world @ vertex.co).dot(outward)
        for obj in artwork
        for vertex in obj.data.vertices
    )


def screen_mesh():
    right, outward, _, outline = pane_outline()
    depth = rear_artwork_depth(outward) - RECESS
    points = [world(right, outward, depth, p) for p in inset(outline, EDGE_CLEARANCE)]
    mesh = bpy.data.meshes.new(NAME)
    mesh.from_pydata(points, [], [tuple(range(len(points)))])
    mesh.update()
    assert mesh.polygons[0].normal.dot(outward) > 0.99999
    return mesh


def screen_material():
    material = bpy.data.materials.new(MATERIAL)
    material.use_nodes = True
    material.diffuse_color = (0.141, 0.144, 0.140, 1)
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = 0.88
    shader.inputs["Specular IOR Level"].default_value = 0.28
    return material


def check_screen(screen):
    right, outward, pane_depth, outline = pane_outline()
    vertices = [screen.matrix_world @ v.co for v in screen.data.vertices]
    depths = [point.dot(outward) for point in vertices]
    assert max(depths) - min(depths) < 0.00005
    clearance = rear_artwork_depth(outward) - max(depths)
    assert abs(clearance - RECESS) < 0.00005
    assert 0.30 < pane_depth - max(depths) < 0.65
    glass = geometry_tree(bpy.data.objects[PANE])
    backing = geometry_tree(screen)
    height_floor = min(p.y for p in outline)
    assert min(v.z for v in vertices) > height_floor
    middle = sum(vertices, Vector((0, 0, 0))) / len(vertices)
    samples, outside = 0, 0
    for index in range(1, 17):
        point = vertices[index * (len(vertices) - 1) // 17]
        for fraction in (0.18, 0.38, 0.58, 0.78, 0.98):
            probe = middle.lerp(point, fraction)
            origin = probe + outward
            pane_hit = glass.ray_cast(origin, -outward, 1.1)
            screen_hit = backing.ray_cast(origin, -outward, 1.1)
            assert pane_hit[0] is not None and screen_hit[0] is not None
            assert pane_hit[3] < screen_hit[3]
            samples += 1
    left = min(p.x for p in outline)
    width = max(p.x for p in outline) - left
    for index in range(1, 16):
        p = Vector((left + width * index / 16, height_floor - 0.02))
        probe = world(right, outward, pane_depth + 0.1, p)
        assert backing.ray_cast(probe, -outward, 1)[0] is None
        outside += 1
    screen.data.calc_loop_triangles()
    return {
        "screenTriangles": len(screen.data.loop_triangles),
        "artworkClearanceM": round(clearance, 5),
        "glassSetbackM": round(pane_depth - max(depths), 5),
        "nestedOpeningSamples": samples,
        "unobstructedDoorHeaderSamples": outside,
    }


def build():
    fanlight, _ = append_saved()
    OUT.mkdir(parents=True, exist_ok=True)
    mesh = screen_mesh()
    material = screen_material()
    mesh.materials.append(material)
    screen = bpy.data.objects.new(NAME, mesh)
    bpy.data.collections[COLLECTION].objects.link(screen)
    screen["destinationCollection"] = COLLECTION
    screen["purpose"] = (
        "Matte grey backing situated behind the Final Sale installation."
    )
    bpy.context.view_layer.update()
    fit = check_screen(screen)
    component = OUT / "component.blend"
    assert not component.exists()
    bpy.data.libraries.write(str(component), {screen}, fake_user=True, compress=True)
    audit = {
        "version": 290,
        "building": "OLD",
        "baselineSha256": BASE_SHA,
        "sourceHashes": fanlight["sourceHashes"],
        "addedObjects": [NAME],
        "archivedObjects": [],
        "changedObjects": [],
        "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component),
        "destinationCollection": COLLECTION,
        "addedFingerprints": {NAME: object_fingerprint(screen)},
        "newMaterialGraphs": {MATERIAL: material_fingerprint(material)},
        "fit": fit,
        "scope": "The grey screen shown behind Final Sale in the dated front photographs. The concealed depth and reflectance are photographic estimates.",
    }
    write(OUT / "audit.json", audit)
    print("OLD_REAR_SCREEN_SAVED", fit, flush=True)


def review():
    append_saved()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"] and sha(BASE) == BASE_SHA
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert NAME in available.objects
        selected.objects = [NAME]
    screen = selected.objects[0]
    collection = bpy.data.collections[COLLECTION]
    collection.objects.link(screen)
    bpy.context.view_layer.update()
    assert object_fingerprint(screen) == audit["addedFingerprints"][NAME]
    assert (
        material_fingerprint(screen.data.materials[0])
        == audit["newMaterialGraphs"][MATERIAL]
    )
    assert check_screen(screen) == audit["fit"]
    right, outward, depth, outline = pane_outline()
    scene = review_scene(
        collection, {"frame": {"right": list(right), "outward": list(outward)}}
    )
    centre = Vector(
        (
            (min(p.x for p in outline) + max(p.x for p in outline)) / 2,
            (min(p.y for p in outline) + max(p.y for p in outline)) / 2,
        )
    )
    target = world(right, outward, depth, centre)
    scene.camera.data.ortho_scale = 7.6
    scene.render.resolution_x = 950
    scene.render.resolution_y = 710
    views = {}
    for label, shift in (("front", 1.4), ("oblique", 5.2)):
        scene.camera.location = target + outward * 13 + right * shift + UP * 0.1
        scene.camera.rotation_euler = (
            (target - scene.camera.location).to_track_quat("-Z", "Y").to_euler()
        )
        path = OUT / f"after-{label}.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha(path)
    write(
        OUT / "fresh-process-verification.json",
        {
            "status": "passed-saved-screen",
            "sourceModelSha256": BASE_SHA,
            "componentSha256": audit["componentSha256"],
            "views": views,
            "fit": audit["fit"],
        },
    )


if __name__ == "__main__":
    build()

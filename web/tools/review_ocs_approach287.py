"""Compare the OCS doorway contacts from one unchanged low street camera."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/ocs-approach287"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tests"))
from verify_ocs_approach287 import append_component, sha256


def review_scene(plan):
    scene = bpy.data.scenes.new("OCS287_approach_review")
    for name in ("OCS_EXTERIOR", "00_SITE"):
        scene.collection.children.link(bpy.data.collections[name])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("OCS287_review_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.72, 0.77, 0.82, 1)
    background.inputs["Strength"].default_value = 0.6

    routes = plan["routeWitnesses"]
    a, b = (Vector((*door["toeProbeXY"][4], 0.30)) for door in routes)
    target = (a + b) / 2
    along = (b - a).normalized()
    outward = Vector((*routes[1]["outwardXY"], 0))
    camera_data = bpy.data.cameras.new("OCS287_street_camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 6.9
    camera.location = target + outward * 6.2 + along * 0.75 + Vector((0, 0, 0.43))
    camera.rotation_euler = (
        (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera = camera

    sun_data = bpy.data.lights.new("OCS287_review_sun", "SUN")
    sun_data.energy = 2.4
    sun_data.angle = 0.12
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    scene.collection.objects.link(sun)
    toward_light = outward * 8 - along * 3 + Vector((0, 0, 4))
    sun.rotation_euler = (-toward_light).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 760
    scene.render.resolution_y = 410
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    return scene


def main():
    plan = json.loads((OUTPUT / "plan.json").read_text())
    audit = json.loads((OUTPUT / "audit.json").read_text())
    proof = json.loads((OUTPUT / "fresh-process-verification.json").read_text())
    assert proof["componentSha256"] == audit["componentSha256"]
    path = ROOT / audit["baseline"]
    assert sha256(path) == audit["baselineSha256"]
    if bpy.data.filepath != str(path):
        bpy.ops.wm.open_mainfile(filepath=str(path))
    addition = append_component(audit)
    scene = review_scene(plan)
    views = {}
    for name, hidden in (("before", True), ("after", False)):
        addition.hide_render = hidden
        path = OUTPUT / f"{name}-shop-approach.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha256(path)
    record = {
        "baselineSha256": audit["baselineSha256"],
        "componentSha256": audit["componentSha256"],
        "renderScope": "Matched native EEVEE low street camera, retained shopfront and paving materials.",
        "views": views,
    }
    (OUTPUT / "render-manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    print("OCS_APPROACH287_REVIEW", views, flush=True)


if __name__ == "__main__":
    main()

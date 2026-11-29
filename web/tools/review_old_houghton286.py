"""Render one matched oblique view of the retained and raised Houghton fan."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/old-houghton286"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tests"))
from verify_old_houghton286 import append_component, sha256, world


def review_scene(collection, plan):
    scene = bpy.data.scenes.new("Houghton286_stone_review")
    scene.collection.children.link(collection)
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Houghton286_review_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.62, 0.70, 0.80, 1)
    background.inputs["Strength"].default_value = 0.5
    right, outward = (Vector(plan["frame"][key]) for key in ("right", "outward"))
    target = world(right, outward, -82.46, 36.16, 6.75)
    camera_data = bpy.data.cameras.new("Houghton286_review_camera")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 11.4
    camera.location = target + outward * 18 + right * 4.6 + Vector((0, 0, 0.65))
    camera.rotation_euler = (
        (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera = camera

    sun_data = bpy.data.lights.new("Houghton286_review_sun", "SUN")
    sun_data.energy = 2.1
    sun_data.angle = 0.06
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    scene.collection.objects.link(sun)
    sun_pos = target + right * 7 + outward * 4 + Vector((0, 0, 6))
    sun.rotation_euler = (target - sun_pos).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 760
    scene.render.resolution_y = 680
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    return scene


def main():
    plan = json.loads((OUTPUT / "plan.json").read_text())
    audit = json.loads((OUTPUT / "audit.json").read_text())
    baseline = ROOT / audit["baseline"]
    assert sha256(baseline) == audit["baselineSha256"] == plan["baselineSha256"]
    if bpy.data.filepath != str(baseline):
        bpy.ops.wm.open_mainfile(filepath=str(baseline))
    addition = append_component(audit)
    scene = review_scene(bpy.data.collections[audit["targetCollection"]], plan)
    views = {}
    for label, hidden in (("before", True), ("after", False)):
        addition.hide_render = hidden
        path = OUTPUT / f"{label}-outer-arch.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha256(path)
    record = {
        "baselineSha256": audit["baselineSha256"],
        "componentSha256": audit["componentSha256"],
        "renderScope": "Matched native EEVEE Houghton façade close-ups with identical camera, daylight, exposure and stone materials.",
        "views": views,
    }
    (OUTPUT / "render-manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    print("OLD_HOUGHTON286_REVIEW", views, flush=True)


if __name__ == "__main__":
    main()

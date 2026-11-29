"""Render matched Sardinia Street crossing views from the Lincoln's Inn Fields side."""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/sardinia-crossing288"

sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "web/tests"))
from verify_sardinia288 import append_component, sha256


def review_scene(plan):
    scene = bpy.data.scenes.new("Sardinia288_crossing_review")
    for name in ("00_SITE", "CKK_EXTERIOR", "SAR_EXTERIOR", "03_PUBLIC_REALM"):
        scene.collection.children.link(bpy.data.collections[name])
    bpy.context.window.scene = scene
    scene.world = bpy.data.worlds.new("Sardinia288_review_daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (0.62, 0.70, 0.78, 1)
    background.inputs["Strength"].default_value = 0.65

    road_axis = Vector((*plan["roadAxisXY"], 0))
    crossing_axis = Vector((*plan["crossingAxisXY"], 0))
    crossing = Vector((*plan["centreXY"], plan["roadSurfaceZ"]))
    target = crossing - road_axis * 1.0 + Vector((0, 0, 0.8))
    camera_data = bpy.data.cameras.new("Sardinia288_crossing_camera")
    camera_data.type = "ORTHO"
    camera_data.ortho_scale = 14.8
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location = (
        crossing + road_axis * 10 + crossing_axis * 0.55 + Vector((0, 0, 5.40))
    )
    camera.rotation_euler = (
        (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    )
    scene.camera = camera

    sun_data = bpy.data.lights.new("Sardinia288_review_sun", "SUN")
    sun_data.energy = 2.15
    sun_data.angle = 0.12
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    scene.collection.objects.link(sun)
    direction = -road_axis * 8 + crossing_axis * 3 - Vector((0, 0, 8))
    sun.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 760
    scene.render.resolution_y = 560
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
    for phase, hidden in (("before", True), ("after", False)):
        addition.hide_render = hidden
        path = OUTPUT / f"{phase}-sardinia-crossing.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        views[str(path.relative_to(ROOT))] = sha256(path)
    result = {
        "baselineSha256": audit["baselineSha256"],
        "componentSha256": audit["componentSha256"],
        "renderScope": "Matched EEVEE view from the Lincoln’s Inn Fields end of Sardinia Street.",
        "views": views,
    }
    (OUTPUT / "render-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    print("SARDINIA288_REVIEW", views, flush=True)


if __name__ == "__main__":
    main()

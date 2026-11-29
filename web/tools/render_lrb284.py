"""Render fixed before/after LRB284 views without saving the native campus.

Both phases share one scene,daylight,exposure,camera and render configuration.
Only the separately verified lower-roof guard is appended between phases.
"""

import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import discard_unused_component_materials, update_scene
from refine_lrb284 import (
    BASE,
    BASE_SHA,
    COMPONENT,
    MATERIAL,
    OUT,
    OWNER,
    check_protected,
    protected_state,
    sha,
)

VIEWS = [
    {
        "name": "whole",
        "target": [75.6, 7, 15],
        "position": [145, -79, 70],
        "orthoScale": 106,
    },
    {
        "name": "low-roof-corner",
        "target": [84, -12, 21],
        "position": [114, -52, 48],
        "orthoScale": 25,
    },
]


def main():
    audit = json.loads((OUT / "audit.json").read_text())
    proof_path = OUT / "fresh-process-verification.json"
    proof = json.loads(proof_path.read_text())
    assert proof["freshBlenderProcess"] and proof["status"] == "passed-native-candidate"
    assert (
        sha(BASE) == BASE_SHA
        and sha(COMPONENT) == audit["componentSha256"] == proof["componentSha256"]
    )
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = protected_state()
    scene = bpy.data.scenes.new("LRB284_FIXED_PREVIEW")
    for name in [OWNER, "LRB_PUBLIC_INTERIOR168_study"]:
        scene.collection.children.link(bpy.data.collections[name])
    bpy.context.window.scene = scene
    world = bpy.data.worlds.new("LRB284_FIXED_DAYLIGHT")
    world.use_nodes = True
    background = world.node_tree.nodes["Background"]
    background.inputs["Strength"].default_value = 0.65
    env = world.node_tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(
        str(ROOT / "web/public/environment/kloppenheim-daylight-1k.hdr"),
        check_existing=True,
    )
    world.node_tree.links.new(env.outputs["Color"], background.inputs["Color"])
    scene.world = world
    light_data = bpy.data.lights.new("LRB284_FIXED_SUN", "SUN")
    light_data.energy, light_data.angle = 1.8, 0.12
    sun = bpy.data.objects.new(light_data.name, light_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = Vector((-0.6, 0.5, -1)).to_track_quat("-Z", "Y").to_euler()
    camera_data = bpy.data.cameras.new("LRB284_FIXED_CAMERA")
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera_data.type, camera_data.clip_end = "ORTHO", 500
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 24, True
    scene.render.resolution_x, scene.render.resolution_y = 1200, 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure, scene.view_settings.gamma = 0, 1
    files = {}
    for phase in ["before", "after"]:
        if phase == "after":
            existing_materials = set(bpy.data.materials.keys())
            with bpy.data.libraries.load(str(COMPONENT), link=False) as (
                _source,
                target,
            ):
                target.objects = list(audit["addedObjects"])
            for obj in target.objects:
                bpy.data.collections[OWNER].objects.link(obj)
                obj.data.materials[0] = bpy.data.materials[MATERIAL]
            discard_unused_component_materials(existing_materials, audit)
        for view in VIEWS:
            camera.location = view["position"]
            camera.rotation_euler = (
                (Vector(view["target"]) - camera.location)
                .to_track_quat("-Z", "Y")
                .to_euler()
            )
            camera_data.ortho_scale = view["orthoScale"]
            destination = OUT / (phase + "-" + view["name"] + ".png")
            scene.render.filepath = str(destination)
            bpy.context.view_layer.update()
            bpy.ops.render.render(write_still=True, scene=scene.name)
            files[str(destination.relative_to(ROOT))] = sha(destination)
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.data.scenes.remove(scene)
    for obj in [camera, sun]:
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    bpy.data.lights.remove(light_data)
    bpy.data.worlds.remove(world)
    update_scene()
    protection = check_protected(before)
    assert sha(BASE) == BASE_SHA
    record = {
        "version": 284,
        "buildingCode": "LRB",
        "baselineSha256": BASE_SHA,
        "componentSha256": sha(COMPONENT),
        "freshVerificationSha256": sha(proof_path),
        "renderScriptSha256": sha(Path(__file__)),
        "views": VIEWS,
        "images": files,
        "sameCameraLightExposureAndScene": True,
        "samples": 24,
        "resolution": [1200, 900],
        "protection": protection,
        "nativeSaved": False,
        "visualReview": "pending-root-inspection",
    }
    (OUT / "render-proof.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n"
    )
    print("LRB284_FIXED_VIEWS_RENDERED", len(files), flush=True)


if __name__ == "__main__":
    main()

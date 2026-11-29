"""Render fixed private SAW269/common-registration comparisons for root.

Fresh Blender, CPU Cycles only. Uses the actual saved common-registration
component, identical cameras/lights for each before/after pair, and no source
visibility/material edits. This is visual evidence, not an acceptance gate.
"""
import importlib.util
import json
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw270/registration-views"
BASE = ROOT / "result/blender/LSE_campus_detailed_v269.blend"
BASE_SHA = "a44026d64bb57cea159a44b1fa96b7b9be13e7d4af034f57d09beb62480ef21b"
COMPONENT = ROOT / "result/blender/saw270/assembly-registration-component.blend"
COMPONENT_SHA = "e988931f3f003472d0cf55a2148787ca0a9989f0f7f11af2daf0fc3c9821b918"
VIEWS = (
    {"id": "central-exterior", "position": [-23, -22, 32], "target": [-64, 10, 13], "lens": 44, "scope": "complete", "size": [1024, 800]},
    {"id": "north-exterior", "position": [-14, 35, 34], "target": [-63, 16, 13], "lens": 46, "scope": "complete", "size": [1024, 800]},
    {"id": "G-to-first-arrival", "position": [-66.06663620086529, 2.800011559146702, 7.1], "target": [-69.86663620086529, 6.800011559146702, 3.45], "lens": 48, "scope": "lower-public", "size": [900, 700]},
    {"id": "ST04-static-roof", "position": [-53.0, 5.0, 24.5], "target": [-61.8, 13.2, 20.3], "lens": 45, "scope": "upper-public-roof", "size": [900, 800]},
)


def helper():
    spec = importlib.util.spec_from_file_location("saw270_view_fingerprint", ROOT/"web/tests/inspect_saw_baseline270.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def camera(scene):
    data = bpy.data.cameras.new("SAW270_PRIVATE_REVIEW_CAMERA")
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    scene.camera = obj
    return obj


def light(scene, name, kind, location, energy, size):
    data = bpy.data.lights.new(name, kind)
    data.energy = energy
    if kind == "AREA":
        data.shape, data.size = "DISK", size
    else:
        data.angle = size
    obj = bpy.data.objects.new(name, data)
    obj.location = location
    obj.rotation_euler = (Vector((-65, 10, 10))-obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(obj)


def selected(name, scope):
    if scope == "complete":
        return True
    public = name == "SAW_SAW_floor_0" or name.startswith(("SAW223_", "SAW233_", "SAW242_"))
    if scope == "upper-public-roof":
        return public or name == "SAW_D5_roof83_upper_terrace"
    return public and not name.startswith("SAW223_") and "floor_18" not in name and "floor_14.1" not in name and "floor_11.1" not in name and "floor_8.1" not in name


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pin = helper()
    assert pin.sha(BASE) == BASE_SHA and pin.sha(COMPONENT) == COMPONENT_SHA
    inspection = json.loads((ROOT/"result/blender/saw269/native-inspection.json").read_text())
    if Path(bpy.data.filepath).resolve() != BASE.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    before = json.loads(json.dumps(pin.inventory(inspection)))
    scene = bpy.data.scenes.new("SAW270_PRIVATE_FIXED_VIEWS")
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("SAW270_PRIVATE_NEUTRAL_WORLD")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.16, .18, .21, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = .7
    scene.world = world
    cam = camera(scene)
    light(scene, "SAW270_PRIVATE_KEY", "AREA", [-25, -30, 50], 3500, 25)
    light(scene, "SAW270_PRIVATE_SUN", "SUN", [-40, 25, 55], 2.1, .12)
    old = {}
    for name in inspection["visibleObjects"]:
        source = bpy.data.objects[name]
        obj = source.copy()
        obj.data = source.data
        obj.name = "SAW270_VIEW_BEFORE_"+name
        obj.parent = None
        obj.matrix_world = source.matrix_world.copy()
        scene.collection.objects.link(obj)
        old[name] = obj
    expected_names = ["SAW270_"+name for name in inspection["visibleObjects"]]
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, target):
        assert set(expected_names) <= set(source.objects)
        target.objects = expected_names
    new = {}
    for obj in target.objects:
        name = obj["retainedSourceName"]
        original = bpy.data.objects[name]
        # Source materials are reused; append suffixes must not alter appearance.
        for index, material in enumerate(original.data.materials):
            obj.data.materials[index] = material
        scene.collection.objects.link(obj)
        new[name] = obj
    bpy.context.window.scene = scene
    scene.view_layers[0].update()
    images = []
    for view in VIEWS:
        cam.location = view["position"]
        cam.rotation_euler = (Vector(view["target"])-cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.lens = view["lens"]
        scene.render.resolution_x, scene.render.resolution_y = view["size"]
        for label, visible, hidden in (("before", old, new), ("after", new, old)):
            for obj in hidden.values():
                obj.hide_render = True
            for name, obj in visible.items():
                obj.hide_render = not selected(name, view["scope"])
            scene.view_layers[0].update()
            path = OUT/(view["id"]+"-"+label+".png")
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            images.append({"view": view["id"], "state": label, "path": str(path.relative_to(ROOT))})
            print("SAW270_FIXED_VIEW", view["id"], label, flush=True)
    after = json.loads(json.dumps(pin.inventory(inspection)))
    assert before == after
    report = {"status": "fixed-comparison-rendered-not-an-acceptance", "baselineSha256": BASE_SHA,
        "componentSha256": COMPONENT_SHA, "views": VIEWS, "images": images,
        "sameCameraLightExposurePerPair": True, "source195ObjectsMaterialsVisibilityUnchanged": True,
        "nativeSaved": False, "engine": "Cycles CPU24samples AgX"}
    (OUT/"render-proof.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")


if __name__ == "__main__":
    main()

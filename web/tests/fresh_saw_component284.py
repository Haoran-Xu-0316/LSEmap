"""Fresh-process evaluated capture of private SAW276 on actual native283.

Root runs this in a new background Blender process after the builder exits.
Rebind existing279materials, verify original195states, and record evaluated
triangles rather than trusting construction parameters or modifier settings.
"""
import importlib.util
import json
import os
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw284"
BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def capture_object(obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        mesh.calc_loop_triangles()
        matrix = evaluated.matrix_world
        return {"name": obj.name, "originalObject": obj.get("originalObject", obj.name),
            "worldMatrix": [list(row) for row in matrix],
            "vertices": [list(vertex.co) for vertex in mesh.vertices],
            "polygons": [list(tri.vertices) for tri in mesh.loop_triangles],
            "materialIndices": [tri.material_index for tri in mesh.loop_triangles],
            "materials": [mat.name for mat in mesh.materials],
            "bounds": [[min((matrix @ vertex.co)[axis] for vertex in mesh.vertices) for axis in range(3)],
                       [max((matrix @ vertex.co)[axis] for vertex in mesh.vertices) for axis in range(3)]],
            "sourceObject": obj.get("sourceObject", obj.name), "retainedSourceName": obj.get("retainedSourceName", obj.name),
            "webGeometrySource": obj.get("webGeometrySource", obj.get("originalObject", obj.name)),
            "sourceGeometryConstructionKind": obj.get("sourceGeometryConstructionKind"),
            "sourceTransformBaked": obj.get("sourceTransformBaked"),
            "destinationCollection": obj.get("destinationCollection", "SAW_EXTERIOR"),
            "publicInteriorDisplayGroup": obj.get("publicInteriorDisplayGroup"),
            "publicFloorDatum": obj.get("publicFloorDatum"), "evaluatedModifiers": [mod.type for mod in obj.modifiers],
            "uvLayers": [{"name": layer.name, "loopCount": len(layer.data)} for layer in mesh.uv_layers]}
    finally:
        evaluated.to_mesh_clear()


def review_views(scene, objects, audit):
    views = module("saw276_fixed_views", "web/tests/render_saw_registration270.py")
    camera = views.camera(scene)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 24
    scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    world = bpy.data.worlds.new("SAW284_PRIVATE_NEUTRAL_WORLD")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (.16, .18, .21, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = .7
    scene.world = world
    views.light(scene, "SAW284_PRIVATE_KEY", "AREA", [-25, -30, 50], 3500, 25)
    views.light(scene, "SAW284_PRIVATE_SUN", "SUN", [-40, 25, 55], 2.1, .12)
    fixed = [dict(view, scope="complete") for view in views.VIEWS if view["id"] not in ("G-to-first-arrival", "ST04-static-roof")]
    camera_config = json.loads((ROOT/"result/blender/saw276/ST04-view-config.json").read_text())
    assert camera_config["hiddenObjects"] == []
    fixed.extend(camera_config["chosenViews"])
    fixed.extend([
        {"id": "south-return", "position": [-36, -20, 25], "target": [-62, 3, 12], "lens": 48, "scope": "complete", "size": [1024, 900]},
        {"id": "source-roof-overview", "position": [-34, -23, 49], "target": [-65, 12, 21], "lens": 41, "scope": "complete", "size": [1280, 1050]},
    ])
    before = []
    source_names = audit["archivedObjects"]+audit["unchangedVisibleObjects"]
    for name in source_names:
        source = bpy.data.objects[name]
        obj = source.copy()
        obj.name = "SAW276_VIEW_BEFORE_"+name
        obj.parent = None
        obj.matrix_world = source.matrix_world.copy()
        scene.collection.objects.link(obj)
        obj.hide_render = False
        obj.hide_viewport = False
        obj.hide_set(False)
        before.append(obj)
    folder = OUT/"fixed-views"
    folder.mkdir(exist_ok=True)
    images = []
    fixed = [view for view in fixed if view["id"] in ("north-exterior", "central-exterior", "source-roof-overview")]
    for view in fixed:
        camera.location = view["position"]
        camera.rotation_euler = (Vector(view["target"])-camera.location).to_track_quat("-Z", "Y").to_euler()
        camera.data.lens = view["lens"]
        scene.render.resolution_x, scene.render.resolution_y = view["size"]
        for mode in ("before", "after"):
            for obj in before:
                obj.hide_render = mode != "before"
            for obj in objects:
                obj.hide_render = mode != "after"
            path = folder/(view["id"]+"-"+mode+".png")
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            images.append(str(path.relative_to(ROOT)))
    return images


def main():
    assert bpy.app.background, "Run in a fresh background Blender process"
    builder = module("saw276_component_builder", "web/tests/build_saw_component284.py")
    pin = module("saw276_fresh_fingerprint", "web/tests/inspect_saw_baseline270.py")
    audit = json.loads((OUT/"audit.json").read_text())
    component = ROOT/audit["componentPath"]
    assert audit["baselineSha256"] == BASE_SHA and pin.sha(BASE) == BASE_SHA
    assert pin.sha(component) == audit["componentSha256"]
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    inspection = json.loads((ROOT/"result/blender/saw269/native-inspection.json").read_text())
    before = builder.verified_source(pin, inspection)
    materials = {mat.name: pin.material_fingerprint(mat) for mat in bpy.data.materials}
    native_st04 = bpy.data.objects["SAW223_ST04_continuous_spiral_waist_and_treads"]
    native_reference = capture_object(native_st04, bpy.context.evaluated_depsgraph_get())
    source_matrix = Matrix(native_reference["worldMatrix"])
    affine = Matrix(json.loads((ROOT/"result/blender/saw270/assembly-matrices.json").read_text())["worldTransform"])
    native_reference["sourceOriginalMatrix"] = native_reference["worldMatrix"]
    native_reference["sourceOriginalBounds"] = native_reference["bounds"]
    native_reference["vertices"] = [list(affine @ source_matrix @ Vector(point)) for point in native_reference["vertices"]]
    native_reference["worldMatrix"] = [list(row) for row in Matrix.Identity(4)]
    native_reference["bounds"] = [[min(point[axis] for point in native_reference["vertices"]) for axis in range(3)],
        [max(point[axis] for point in native_reference["vertices"]) for axis in range(3)]]
    native_reference["originalObject"] = native_st04.name
    native_reference["referencePolicy"] = "Native283actual evaluated vertices transformed numerically byA; no ObjectTRSassignment"
    native_reference["baselineSha256"] = BASE_SHA
    scene = bpy.data.scenes.new("SAW284_PRIVATE_FRESH_GEOMETRY")
    with bpy.data.libraries.load(str(component), link=False) as (source, target):
        assert set(audit["addedObjects"]) <= set(source.objects)
        # Blender replaces request-list strings with loaded IDs in place.
        # Give the loader its own list; audit identities remain strings.
        target.objects = list(audit["addedObjects"])
    objects = []
    for obj in target.objects:
        assert obj.name in audit["addedObjects"]
        obj.data.materials.clear()
        for name in audit["replacementMaterialBindings"][obj.name]:
            obj.data.materials.append(bpy.data.materials[name])
        scene.collection.objects.link(obj)
        obj.hide_set(False)
        objects.append(obj)
    for mat in list(bpy.data.materials):
        if mat.name not in materials and mat.users == 0:
            bpy.data.materials.remove(mat)
    for name in audit["unchangedVisibleObjects"]:
        source = bpy.data.objects[name]
        obj = source.copy()
        obj.name = "SAW276_CONTEXT_"+name
        obj.parent = None
        obj.matrix_world = source.matrix_world.copy()
        obj["originalObject"] = name
        scene.collection.objects.link(obj)
        obj.hide_render = False
        obj.hide_viewport = False
        obj.hide_set(False)
        objects.append(obj)
    bpy.context.window.scene = scene
    for layer in scene.view_layers:
        layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    capture = {"baselineSha256": BASE_SHA, "sourceReference269Sha256": audit["sourceReference269Sha256"],
        "componentSha256": audit["componentSha256"], "freshBlenderProcess": True, "blenderProcessId": os.getpid(),
        "evaluated": True, "nativeST04EvaluatedReference": native_reference, "objects": [capture_object(obj, graph) for obj in objects]}
    (OUT/"fresh-capture.json").write_text(json.dumps(capture, ensure_ascii=False, separators=(",", ":"))+"\n")
    assert before == json.loads(json.dumps(pin.inventory(inspection)))
    assert materials == {name: pin.material_fingerprint(bpy.data.materials[name]) for name in materials}
    assert pin.sha(BASE) == BASE_SHA
    # All views include the whole building, roofs and public structure.
    bpy.context.window.scene = scene
    images = review_views(scene, objects, audit)
    assert before == json.loads(json.dumps(pin.inventory(inspection)))
    report = {"status": "fresh-capture-complete-awaiting-independent-geometry-and-visual-review",
        "baselineSha256": BASE_SHA, "sourceReference269Sha256": audit["sourceReference269Sha256"],
        "componentSha256": audit["componentSha256"], "freshBlenderProcess": True, "blenderProcessId": os.getpid(),
        "freshCaptureSha256": pin.sha(OUT/"fresh-capture.json"), "original195ObjectsUnchanged": True,
        "originalMaterialsUnchanged": True, "formalNativeSaved": False, "evaluatedModifierGeometry": True,
        "candidateAccepted": False, "images": images}
    (OUT/"fresh-proof.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print("SAW276_FRESH_CAPTURE", len(objects), len(images), flush=True)


if __name__ == "__main__":
    main()

"""Build the complete private SAW284 folded-roof component on verified native283.

Run only in root's serial Blender process. Open283once, compare195source
fingerprints against authentic269capture, then create independent replacement
meshes. No source object, source material or complete native is saved/changed.
"""
import importlib.util
import json
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw284"
BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
SOURCE_SHA = "a44026d64bb57cea159a44b1fa96b7b9be13e7d4af034f57d09beb62480ef21b"
OUTPUT = OUT / "component.blend"


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def verified_source(pin, inspection):
    actual = json.loads(json.dumps(pin.inventory(inspection)))
    expected = json.loads((ROOT/"result/blender/saw270/baseline-preservation.json").read_text())["fingerprints269"]
    assert set(actual) == set(expected) and len(actual) == 195
    differences = [name for name in actual if pin.digest_json(actual[name]) != expected[name]]
    assert not differences, f"Actual279SAWdiffersfromfrozen269: {differences}"
    return actual


def new_mesh(record):
    mesh = bpy.data.meshes.new(record["name"]+"_mesh")
    mesh.from_pydata(record["vertices"], [], record["polygons"])
    mesh.update()
    for name in record["materials"]:
        mesh.materials.append(bpy.data.materials[name])
    smooth = record.get("smoothFaces")
    for index, face in enumerate(mesh.polygons):
        face.material_index = record["materialIndices"][index]
        if smooth is not None:
            face.use_smooth = smooth[index]
    if record.get("uvLayers"):
        for layer in record["uvLayers"]:
            uv = mesh.uv_layers.new(name=layer["name"])
            assert len(layer["uv"]) == len(mesh.loops)
            for index, value in enumerate(layer["uv"]):
                uv.data[index].uv = value
    else:
        source = bpy.data.objects[record["originalObject"]]
        layer_name = source.data.uv_layers[0].name if source.data.uv_layers else "MetricUV"
        uv = mesh.uv_layers.new(name=layer_name)
        for face in mesh.polygons:
            axis = max(range(3), key=lambda i: abs(face.normal[i]))
            coordinates = [i for i in range(3) if i != axis]
            for corner, loop_index in enumerate(face.loop_indices):
                point = mesh.vertices[mesh.loops[loop_index].vertex_index].co
                uv.data[loop_index].uv = [(0, 0), (1, 0), (1, 1), (0, 1)][corner] if record.get("uvMode") == "pv-unit-quad" else (point[coordinates[0]], point[coordinates[1]])
    return mesh


def create_object(record, group_helper):
    source = bpy.data.objects[record["originalObject"]]
    obj = source.copy()
    obj.name = record["name"]
    obj.animation_data_clear()
    obj.constraints.clear()
    obj.parent = None
    retained = record.get("kind") == "retained-native-data"
    if retained:
        # All15retained public sources are modifier-free. A contains the
        # required correction of the old skew guide; Object TRS cannot store
        # that shear. Bake the full intended world matrix into a unique mesh.
        assert not source.modifiers, "Retained modifier order needs a separate evaluated proof"
        assert source.data.shape_keys is None
        obj.data = source.data.copy()
        obj.data.transform(Matrix(record["worldMatrix"]))
        obj.data.update()
        obj["sourceRegistrationMatrix"] = [value for row in record["worldMatrix"] for value in row]
        obj["sourceTransformBaked"] = True
        obj["sourceGeometryConstructionKind"] = "modifier-free-native-data-with-full-matrix-baked"
    else:
        obj.data = new_mesh(record)
        assert Matrix(record["worldMatrix"]) == Matrix.Identity(4), "Authored meshes are already in world coordinates"
        obj["sourceTransformBaked"] = False
        obj["sourceGeometryConstructionKind"] = "authored-world-space-mesh-native-bevel-after-rebuild"
    # Keep authored bevel settings on remapped source hardware/walls; all source
    # modifiers are BEVEL only. New solids without native bevel stay unbevelled.
    assert all(mod.type == "BEVEL" for mod in obj.modifiers)
    obj.delta_location = (0, 0, 0)
    obj.delta_rotation_euler = (0, 0, 0)
    obj.delta_rotation_quaternion = (1, 0, 0, 0)
    obj.delta_scale = (1, 1, 1)
    obj.matrix_world = Matrix.Identity(4)
    obj.hide_render = False
    obj.hide_viewport = False
    for key in ("sourceObject", "retainedSourceName", "originalObject", "destinationCollection"):
        obj[key] = record[key]
    obj["webGeometrySource"] = source.get("webGeometrySource", source.name)
    obj["sourceReference269Sha256"] = SOURCE_SHA
    obj["integrationBaselineSha256"] = BASE_SHA
    obj["roofApproximation284"] = "DD-constrained-estimated-transverse-folds-not-asbuilt"
    obj["candidateAccepted"] = False
    obj["componentEdition"] = 284
    if "publicInteriorDisplayGroupPolicy" in record:
        inherited = group_helper.public_interior_display_group("SAW", source)
        obj["publicInteriorDisplayGroup"] = record.get("publicInteriorDisplayGroup", inherited)
        obj["inheritedSourceDisplayGroup"] = inherited
    if "publicFloorDatum" in record:
        obj["publicFloorDatum"] = record["publicFloorDatum"]
    return obj


def main():
    pin = module("saw276_fingerprint", "web/tests/inspect_saw_baseline270.py")
    canonical = module("saw276_canonical_fingerprint", "web/tools/integrate_exterior_round194.py")
    groups = module("saw276_public_groups", "web/tools/public_interior_objects.py")
    assert pin.sha(BASE) == BASE_SHA
    payload_path = OUT/"construction-payload.json"
    payload = json.loads(payload_path.read_text())
    assert payload["baselineSha256"] == BASE_SHA and payload["sourceReference269Sha256"] == SOURCE_SHA
    inspection = json.loads((ROOT/"result/blender/saw269/native-inspection.json").read_text())
    if Path(bpy.data.filepath).resolve() != BASE.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    assert len(bpy.data.objects) == 8780 and len(bpy.data.materials) == 2357
    before = verified_source(pin, inspection)
    material_before = {mat.name: pin.material_fingerprint(mat) for mat in bpy.data.materials}
    scene = bpy.data.scenes.new("SAW284_PRIVATE_COMPLETE_COMPONENT")
    public = bpy.data.collections.new("SAW284_PRIVATE_PUBLIC")
    exterior = bpy.data.collections.new("SAW284_PRIVATE_EXTERIOR")
    scene.collection.children.link(public)
    scene.collection.children.link(exterior)
    built, material_bindings, display_groups = [], {}, {}
    for record in payload["objects"]:
        obj = create_object(record, groups)
        owner = public if "publicInteriorDisplayGroupPolicy" in record else exterior
        owner.objects.link(obj)
        obj.hide_set(False)
        built.append(obj)
        material_bindings[obj.name] = [mat.name for mat in obj.data.materials]
        if "publicInteriorDisplayGroup" in obj:
            display_groups[obj.name] = obj["publicInteriorDisplayGroup"]
    bpy.context.window.scene = scene
    for layer in scene.view_layers:
        layer.update()
    bpy.context.view_layer.update()
    source_mapping = {}
    for record, obj in zip(payload["objects"], built, strict=True):
        source = bpy.data.objects[record["originalObject"]]
        retained = record.get("kind") == "retained-native-data"
        expected = [Matrix(record["worldMatrix"]) @ vertex.co for vertex in source.data.vertices] if retained else [Matrix(record["worldMatrix"]) @ Vector(point) for point in record["vertices"]]
        assert len(expected) == len(obj.data.vertices)
        error = max(((obj.matrix_world @ vertex.co)-point).length for vertex, point in zip(obj.data.vertices, expected, strict=True))
        assert obj.matrix_world == Matrix.Identity(4) and error < .00002, (obj.name, error)
        assert obj["webGeometrySource"] == source.get("webGeometrySource", source.name)
        if retained:
            assert pin.mesh_fingerprint(obj.data)["uv"] == pin.mesh_fingerprint(source.data)["uv"]
        source_mapping[obj.name] = {"sourceObject": source.name, "retainedSourceName": obj["retainedSourceName"],
            "webGeometrySource": obj["webGeometrySource"], "constructionKind": obj["sourceGeometryConstructionKind"],
            "objectMatrixIdentity": True, "maximumSavedVertexWorldErrorMetres": error,
            "retainedSourceModifierCount": len(source.modifiers) if retained else None,
            "modifierPolicy": "Modifier-free native mesh transformed exactly" if retained else "Authored world-space base mesh; original BEVEL runs afterwards with the unchanged nominal width parameter in world metres; local clamp may differ on rebuilt corners. No pointwise equality with old evaluated bevel is claimed."}
    # Serialize the isolated component before any review cameras/context clones.
    bpy.data.libraries.write(str(OUTPUT), {scene}, fake_user=True)
    assert before == json.loads(json.dumps(pin.inventory(inspection)))
    assert material_before == {mat.name: pin.material_fingerprint(mat) for mat in bpy.data.materials}
    assert pin.sha(BASE) == BASE_SHA
    report = {"version": 284, "building": "SAW", "candidateOnly": True, "baseline": str(BASE.relative_to(ROOT)),
        "destinationCollection": "SAW_EXTERIOR", "targetCollection": "SAW_EXTERIOR",
        "status": "complete-private-component-awaiting-fresh-proof-and-visual-review", "candidateAccepted": False,
        "baselinePath": str(BASE.relative_to(ROOT)), "baselineSha256": BASE_SHA, "sourceReference269Sha256": SOURCE_SHA,
        "componentPath": str(OUTPUT.relative_to(ROOT)), "componentSha256": pin.sha(OUTPUT), "componentBytes": OUTPUT.stat().st_size,
        "constructionPayloadSha256": pin.sha(payload_path), "sourceMassPlanSha256": payload["sourceMassPlanSha256"],
        "addedObjects": [obj.name for obj in built],
        "addedFingerprints": {obj.name: canonical.object_fingerprint(obj) for obj in built},
        "objectOwners": {obj.name: obj["destinationCollection"] for obj in built},
        "publicObjects": list(display_groups),
        "sourceHashes": {path: pin.sha(ROOT/path) for path in [
            "result/blender/saw270/native-visible-meshes.json", "result/blender/saw270/assembly-matrices.json",
            "result/blender/saw270/baseline-preservation.json", "result/blender/saw284/mass-plan.json",
            "result/blender/saw276/ST03-whiteband-study.json", "result/blender/saw269/native-inspection.json",
            "result/blender/saw276/ST04-view-config.json", "result/blender/saw284/source-evidence.json",
            "web/tools/prepare_saw_folded284.py", "web/tools/saw_folded_roof284.py",
            "web/tools/saw_envelope_geometry270.py", "web/tools/prepare_saw_roofs_complete270.py",
            "web/tools/prepare_saw_accessories270.py"]},
        "sourcePlan": str(payload_path.relative_to(ROOT)), "sourcePlanSha256": pin.sha(payload_path),
        "authoringScriptSha256": pin.sha(Path(__file__)),
        "verificationScriptSha256": pin.sha(ROOT/"web/tests/verify_saw_component284.py"),
        "noFullNativeSaved": True,
        "scope": "SAW roof folds constrained by DD, estimated transverse continuation, coordinated envelope/terraces, preserved aperture/material pattern, bounded estimated ST03coordination and existing public floors",
        "limitations": payload["proof"]["sourcePolicies"], "archivedObjects": payload["archivedObjects"], "changedObjects": [],
        "unchangedVisibleObjects": payload["unchangedVisibleObjects"], "original195ObjectsUnchanged": True,
        "originalMaterialsUnchanged": True, "newMaterials": 0, "formalNativeSaved": False,
        "sourceMappings": source_mapping, "sourceMappingComparedObjects": len(source_mapping),
        "replacementMaterialBindings": material_bindings,
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in built},
        "replacementCollections": {obj.name: obj["destinationCollection"] for obj in built},
        "sourceToReplacementObjects": payload["sourceToReplacementObjects"], "publicInteriorDisplayGroups": display_groups,
        "interiorAdditionalObjectsSourceMapping": {name: payload["sourceToReplacementObjects"][name]
            for name in payload["archivedObjects"] if name.startswith(("SAW223_", "SAW233_", "SAW242_"))},
        "geometryProofPath": "result/blender/saw284/geometry-proof.json", "freshProofPath": "result/blender/saw284/fresh-proof.json",
        "proof": payload["proof"]}
    (OUT/"audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print("SAW276_COMPONENT", len(built), OUTPUT.stat().st_size, flush=True)


if __name__ == "__main__":
    main()

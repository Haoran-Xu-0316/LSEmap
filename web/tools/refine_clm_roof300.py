"""Turn the two active Clement House roof surfaces toward daylight."""

import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, update_scene

BASE = ROOT / "result/blender/v299-verified/LSE_campus_detailed_v299.blend"
BASE_SHA = "44e3a608596f1b79b67d85f6f39ff7730158a7ad61e7b81723fb0ec6e76f4ee9"
OUT = ROOT / "result/blender/clm-roof300"
COLLECTION = "CLM_EXTERIOR"
ROOFS = (
    ("CLM_D3_mansard_flat_top", "CLM300_outward_flat_roof", 13),
    ("CLM_NEXT_CURVED152_fifth_registered_roof_aperture", "CLM300_outward_slate_roof", 34),
)


def face_surfaces(mesh):
    """Compare the original points and corner UVs independently of winding."""
    return sorted(
        (face.material_index, face.use_smooth, sorted(
            (tuple(mesh.vertices[mesh.loops[index].vertex_index].co),
             tuple(tuple(layer.data[index].uv) for layer in mesh.uv_layers))
            for index in face.loop_indices))
        for face in mesh.polygons
    )


def verify_fit():
    data = []
    for original_name, replacement_name, count in ROOFS:
        original, replacement = (bpy.data.objects[name] for name in (original_name, replacement_name))
        assert replacement.matrix_world == original.matrix_world
        assert list(replacement.data.materials) == list(original.data.materials)
        assert [layer.name for layer in replacement.data.uv_layers] == [layer.name for layer in original.data.uv_layers]
        assert face_surfaces(replacement.data) == face_surfaces(original.data)
        assert len(original.data.polygons) == len(replacement.data.polygons) == count
        normal_transform = original.matrix_world.to_3x3().inverted().transposed()
        minimum_up = 1.0
        for before, after in zip(original.data.polygons, replacement.data.polygons):
            outward = (normal_transform @ after.normal).normalized()
            inward = (normal_transform @ before.normal).normalized()
            assert outward.z > 0.01 and outward.dot(inward) < -0.99999
            minimum_up = min(minimum_up, outward.z)
        data.append({"roof": replacement_name, "faces": count, "minimumUpwardNormal": round(minimum_up, 6),
                     "sameSurfaceAndUVs": True})
    return {"facesReoriented": sum(item["faces"] for item in data), "roofs": data}


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists() and sha(BASE) == BASE_SHA
    if bpy.data.filepath != str(BASE):
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    collection = bpy.data.collections[COLLECTION]
    added = []
    for original_name, name, count in ROOFS:
        source = collection.objects[original_name]
        assert name not in bpy.data.objects and not source.hide_render
        assert not source.modifiers and not source.data.has_custom_normals
        assert len(source.data.polygons) == count
        state = object_fingerprint(source)
        replacement = source.copy()
        replacement.data = source.data.copy()
        replacement.name = replacement.data.name = name
        replacement["originalObject"] = source.name
        replacement["destinationCollection"] = COLLECTION
        replacement["webGeometrySource"] = geometry_policy_name(source)
        for face in replacement.data.polygons:
            face.flip()
        replacement.data.update()
        collection.objects.link(replacement)
        added.append(replacement)
        assert object_fingerprint(source) == state
    update_scene()
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 300, "building": "CLM", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "addedObjects": [obj.name for obj in added],
        "archivedObjects": [original for original, _, _ in ROOFS], "changedObjects": [],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in added},
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials] for obj in added},
        "newMaterialGraphs": {}, "sourceHashes": {}, "fit": fit,
        "scope": "Reverse only the inward-facing flat cap and outer slate mansard surfaces. Preserve the roof footprint, existing dormer apertures, material graph and corner UVs.",
    })
    print("CLM300_ROOFS", fit, flush=True)


if __name__ == "__main__":
    build()

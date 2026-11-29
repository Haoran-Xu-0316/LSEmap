"""Certify only CBG teaching-wing closed panes for existing near-surface rendering.

Open native283 and write one independent replacement component. Every source
mesh, UV, normal, optical value and independent room is retained. No CLI options,
new geometry, opacity change, native save, metadata or public asset writes.
"""

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
OUT = ROOT / "result/blender/cbg284"
OWNER = "CBG_EXTERIOR"
SOURCE = "CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_teaching_glazing"
NEW = "CBG284_teaching_closed_glazing"
MATERIAL = "CBG284_teaching_closed_glass"


def sha(path):
    import hashlib

    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def capture():
    import bpy
    from refine_houghton262 import capture as original

    value = original()
    value["baselineSha256"] = SHA
    value["images"] = sorted(i.name for i in bpy.data.images)
    return value


def protection(before, added=(), archived=(), material_added=()):
    after = capture()
    for name, old in before["objects"].items():
        expected = dict(old)
        if name in archived:
            expected["hidden"] = True
        assert after["objects"][name] == expected, name
        visibility = list(before["visibility"][name])
        if name in archived:
            visibility[0] = visibility[2] = True
        assert after["visibility"][name] == visibility, name
    assert set(after["objects"]) == set(before["objects"]) | set(added)
    assert set(after["materials"]) == set(before["materials"]) | set(material_added)
    assert all(
        after["materials"][name] == old for name, old in before["materials"].items()
    )
    for key in ["rooms", "campusRooms", "images"]:
        assert after[key] == before[key], key
    assert len(after["rooms"]) == 35 and sha(BASE) == SHA
    return {
        "originalObjects": len(before["objects"]),
        "originalMaterials": len(before["materials"]),
        "independentRooms": len(after["rooms"]),
        "sourceGeometryUVNormalsModifiersAndOwnersExact": True,
        "originalMaterialGraphsExact": True,
        "unlistedVisibilityAndImagesExact": True,
    }


def load_component(audit):
    import bpy
    from integrate_exterior_round194 import set_layer_hidden, update_scene

    with bpy.data.libraries.load(str(ROOT / audit["componentPath"]), link=False) as (
        _,
        destination,
    ):
        destination.objects = list(audit["addedObjects"])
    for obj in destination.objects:
        bpy.data.collections[OWNER].objects.link(obj)
        obj.hide_render = False
        set_layer_hidden(obj, False)
    bpy.data.objects[SOURCE].hide_render = True
    set_layer_hidden(bpy.data.objects[SOURCE], True)
    update_scene()


def build():
    import bpy

    sys.path.insert(0, str(ROOT / "web/tools"))
    sys.path.insert(0, str(ROOT / "web/tests"))
    from integrate_exterior_round194 import object_fingerprint, update_scene
    from refine_portsmouth_exterior207 import material_fingerprint
    from verify_cbg284 import geometry_proof

    inspection = json.loads((OUT / "native-inspection.json").read_text())
    assert sha(BASE) == inspection["baselineSha256"] == SHA
    row = next(r for r in inspection["visibleCBG"] if r["name"] == SOURCE)
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = capture()
    assert len(before["objects"]) == 8780 and len(before["materials"]) == 2357
    write(OUT / "protected-source-state.json", before)
    source = bpy.data.objects[SOURCE]
    assert object_fingerprint(source) == row["fingerprint"]
    assert len(source.data.materials) == 1 and not source.hide_render
    previous = source.data.materials[0]
    assert not previous.get("webClosedGlazing")
    assert abs(previous.get("webOpacity") - 0.4) < 1e-7
    candidate = source.copy()
    candidate.data = source.data.copy()
    candidate.name = NEW
    material = previous.copy()
    material.name = MATERIAL
    material["webClosedGlazing"] = True
    candidate.data.materials[0] = material
    candidate["originalObject"] = SOURCE
    candidate["webGeometrySource"] = source.get("webGeometrySource", SOURCE)
    candidate["destinationCollection"] = OWNER
    candidate["sourceScope"] = (
        "Closed teaching panes only; optical values and all original mesh data retained"
    )
    bpy.data.collections[OWNER].objects.link(candidate)
    candidate.hide_render = False
    proof = geometry_proof(source, candidate)
    protection(before, [NEW], material_added=[MATERIAL])
    component = OUT / "component.blend"
    bpy.data.libraries.write(str(component), {candidate}, fake_user=False)
    evidence = [
        "data/collections/exteriors/images/cbg_rshp_020.jpg",
        "data/collections/exteriors/images/cbg_rshp_026.jpg",
        "data/collections/cbg_facade_contractor/photo-6.jpg",
        "result/blender/cbg-teaching204/audit.json",
        "result/blender/cbg284/native-inspection.json",
        "web/src/surface-materials.js",
    ]
    audit = {
        "version": 284,
        "building": "CBG",
        "status": "bounded-closed-teaching-glass-candidate",
        "baseline": str(BASE.relative_to(ROOT)),
        "baselineSha256": SHA,
        "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component),
        "targetCollection": OWNER,
        "destinationCollection": OWNER,
        "addedObjects": [NEW],
        "archivedObjects": [SOURCE],
        "changedObjects": [],
        "objectOwners": {NEW: OWNER},
        "addedFingerprints": {NEW: object_fingerprint(candidate)},
        "replacementMaterialBindings": {NEW: [MATERIAL]},
        "newMaterials": 1,
        "newMaterialGraphs": {MATERIAL: material_fingerprint(material)},
        "addedMaterialFingerprints": {MATERIAL: material_fingerprint(material)},
        "sourceMaterial": previous.name,
        "sourceHashes": {p: sha(ROOT / p) for p in evidence},
        "verification": proof,
        "newGeometry": 0,
        "noFullNativeSaved": True,
        "scope": "One teaching-wing glazing batch only. Certify its outward closed shells for the existing FrontSide viewer policy; no alpha, color, PBR, mesh, normal, UV, frame, stone or room changes.",
        "photoCaptureDate": None,
        "limitations": [
            "Inherited pane divisions and building dimensions remain estimates.",
            "Web opacity0.40 is a retained presentation value, not measured optical transmission.",
            "No complete teaching-room interior is reconstructed or asserted.",
        ],
        "authoringScriptSha256": sha(Path(__file__)),
        "verificationScriptSha256": sha(ROOT / "web/tests/verify_cbg284.py"),
    }
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    load_component(audit)
    assert object_fingerprint(bpy.data.objects[NEW]) == audit["addedFingerprints"][NEW]
    audit["protection"] = protection(before, [NEW], [SOURCE], [MATERIAL])
    audit["componentReopened"] = True
    audit["verificationAfterReopen"] = geometry_proof(
        bpy.data.objects[SOURCE], bpy.data.objects[NEW]
    )
    write(OUT / "audit.json", audit)
    print(
        "CBG284_COMPONENT_READY",
        proof["closedOutwardComponents"],
        audit["componentSha256"],
        flush=True,
    )


if __name__ == "__main__":
    build()

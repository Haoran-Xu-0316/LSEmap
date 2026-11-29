"""Read CBG teaching glazing and backing in native283; never edit or save."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/LSE_campus_detailed_v283.blend"
SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
OUT = ROOT / "result/blender/cbg284/native-inspection.json"
OWNER = "CBG_EXTERIOR"
TARGET = "CBG205_PODIUM_shared_edge_retained_CBG204_TEACHING_teaching_glazing"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    sys.path.insert(0, str(ROOT / "web/tools"))
    sys.path.insert(0, str(ROOT / "web/tests"))
    from inspect_cbg274 import bounds, components, material_record
    from integrate_exterior_round194 import object_fingerprint, update_scene
    from refine_portsmouth_exterior207 import material_fingerprint

    assert digest(BASE) == SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    before = {o.name: object_fingerprint(o) for o in bpy.data.objects}
    material_before = {m.name: material_fingerprint(m) for m in bpy.data.materials}
    mapping = json.loads(
        (
            ROOT / "result/blender/cbg-georegistration202/rebuild-mapping.json"
        ).read_text()
    )
    frame = mapping["frame"]
    origin = Vector((*frame["origin_G7_SW_world"], 0))
    ex, ey = (Vector((*frame[k], 0)) for k in ["x_unit_SW", "y_unit_SE_rear"])

    def local(point):
        d = point - origin
        return [d.dot(ex), d.dot(ey), point.z]

    def world(point):
        return origin + ex * point[0] + ey * point[1] + Vector((0, 0, point[2]))

    eligible = set(bpy.data.scenes["00_CAMPUS_COMPLETE"].objects)
    excluded = set()

    def walk(layer, inherited=False):
        off = inherited or layer.exclude or layer.collection.hide_render
        if off:
            excluded.update(layer.collection.all_objects)
        for child in layer.children:
            walk(child, off)

    walk(bpy.data.scenes["00_CAMPUS_COMPLETE"].view_layers[0].layer_collection)
    current = sorted(
        {
            o
            for name in ["CBG_EXTERIOR", "CBG_PUBLIC_INTERIOR_study"]
            for o in bpy.data.collections[name].all_objects
            if o.type == "MESH"
            and len(o.data.vertices)
            and not o.hide_render
            and o in eligible
            and o not in excluded
        },
        key=lambda o: o.name,
    )
    rows, trees = [], []
    for obj in current:
        points = [local(obj.matrix_world @ v.co) for v in obj.data.vertices]
        groups = components(obj.data)
        records, selected = [], set()
        for i, vertices in enumerate(groups):
            extent = bounds([points[v] for v in vertices])
            lo, hi = extent
            if hi[0] < -14.5 or hi[2] < -0.3 or lo[2] > 27:
                continue
            records.append(
                {
                    "component": i,
                    "vertices": vertices,
                    "localBounds": extent,
                    "localCentre": [(a + b) / 2 for a, b in zip(lo, hi)],
                }
            )
            selected.update(vertices)
        row = {
            "name": obj.name,
            "fingerprint": before[obj.name],
            "owners": sorted(c.name for c in obj.users_collection),
            "matrixWorld": [list(r) for r in obj.matrix_world],
            "localBounds": bounds(points),
            "components": records,
            "allComponentCount": len(groups),
            "vertices": len(obj.data.vertices),
            "faces": len(obj.data.polygons),
            "materials": [
                dict(
                    material_record(m),
                    transmission=float(
                        m.node_tree.nodes["Principled BSDF"]
                        .inputs["Transmission Weight"]
                        .default_value
                    )
                    if m.use_nodes and m.node_tree.nodes.get("Principled BSDF")
                    else None,
                    webClosedGlazing=m.get("webClosedGlazing"),
                )
                for m in obj.data.materials
            ],
            "modifiers": [{"name": m.name, "type": m.type} for m in obj.modifiers],
        }
        if obj.name == TARGET or ("curtain_with_door_apertures" in obj.name):
            row["selectedVertices"] = [
                {
                    "index": i,
                    "objectLocal": list(obj.data.vertices[i].co),
                    "world": list(obj.matrix_world @ obj.data.vertices[i].co),
                    "facadeLocal": points[i],
                }
                for i in sorted(selected)
            ]
            row["selectedFaces"] = [
                {
                    "index": f.index,
                    "vertices": list(f.vertices),
                    "materialIndex": f.material_index,
                    "smooth": f.use_smooth,
                    "uvs": {
                        uv.name: [list(uv.data[i].uv) for i in f.loop_indices]
                        for uv in obj.data.uv_layers
                    },
                }
                for f in obj.data.polygons
                if set(f.vertices) <= selected
            ]
        rows.append(row)
        vertices = [obj.matrix_world @ v.co for v in obj.data.vertices]
        trees.append(
            (
                obj,
                BVHTree.FromPolygons(
                    vertices,
                    [list(p.vertices) for p in obj.data.polygons],
                    all_triangles=False,
                ),
            )
        )
    outline = mapping["houghton_teaching_block"]["GIS_polygon_local"]
    area = sum(
        a[0] * b[1] - b[0] * a[1] for a, b in zip(outline, outline[1:] + outline[:1])
    )
    target = next(r for r in rows if r["name"] == TARGET)
    probes = []
    for component in target["components"]:
        centre = Vector(component["localCentre"])
        if centre.z < 0.5:
            continue
        candidates = []
        for edge, (a, b) in enumerate(zip(outline, outline[1:] + outline[:1])):
            if edge < 2:
                continue
            start, end = Vector(a), Vector(b)
            axis = (end - start).normalized()
            distance = max(
                0, min((Vector(centre[:2]) - start).dot(axis), (end - start).length)
            )
            foot = start + axis * distance
            candidates.append(((Vector(centre[:2]) - foot).length, edge, axis))
        delta, edge, axis = min(candidates, key=lambda r: r[0])
        assert delta < 0.1
        outward = Vector((axis.y, -axis.x)) * (1 if area > 0 else -1)
        direction = -(ex * outward.x + ey * outward.y)
        start = world(centre) - direction * 1.5
        hits = []
        for obj, tree in trees:
            cursor, elapsed = start.copy(), 0.0
            for index in range(8):
                point, normal, face, distance = tree.ray_cast(
                    cursor, direction, 5 - elapsed
                )
                if point is None:
                    break
                travelled = elapsed + distance
                if travelled > 5:
                    break
                polygon = obj.data.polygons[face]
                material = obj.data.materials[polygon.material_index]
                hits.append(
                    {
                        "object": obj.name,
                        "distanceM": travelled,
                        "pointLocal": local(point),
                        "normalWorld": list(normal),
                        "face": face,
                        "material": material.name,
                        "webOpacity": material.get("webOpacity"),
                    }
                )
                cursor, elapsed = point + direction * 0.0005, travelled + 0.0005
        hits.sort(key=lambda r: r["distanceM"])
        probes.append(
            {
                "component": component["component"],
                "edge": edge,
                "centreLocal": list(centre),
                "outwardLocal": list(outward),
                "hits": hits,
            }
        )
    assert {o.name: object_fingerprint(o) for o in bpy.data.objects} == before
    assert {
        m.name: material_fingerprint(m) for m in bpy.data.materials
    } == material_before
    assert digest(BASE) == SHA
    result = {
        "baseline": str(BASE.relative_to(ROOT)),
        "baselineSha256": SHA,
        "readOnly": True,
        "nativeSaved": False,
        "originalObjects": len(before),
        "originalMaterials": len(material_before),
        "frame": frame,
        "target": TARGET,
        "visibleCBG": rows,
        "glazingCentreProbes": probes,
        "inspectorScriptSha256": digest(Path(__file__)),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print("CBG284_READ_ONLY_READY", len(rows), len(probes), flush=True)


if __name__ == "__main__":
    main()

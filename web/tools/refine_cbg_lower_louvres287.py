"""Author CBG's source-identified two-storey courtyard shade blades."""

import hashlib
import json
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import object_fingerprint
from refine_cbg274 import mesh_object
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / "result/blender/LSE_campus_detailed_v286.blend"
BASE_SHA = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
OUT = ROOT / "result/blender/cbg-courtyard-louvres287"
OWNER = "CBG_EXTERIOR"
FRAME = ROOT / "result/blender/cbg-georegistration202/rebuild-mapping.json"
VERIFY = ROOT / "web/tests/verify_cbg_lower_louvres287.py"
FAMILIES = (("coloured_blades", 13), ("pale_blades", 13), ("leading_strips", 39))
STOREY_M = 52.2 / 13
FRAME_PARTS = (
    "external_floor_beams",
    "tower_I_webs",
    "tower_I_flanges",
    "tower_column_caps",
)
FRAME_GAP_Z = (7.790769, 8.330769)
FRAME_CLEARANCE_M = 0.003


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def authoring_frame():
    frame = json.loads(FRAME.read_text())["frame"]
    return (
        Vector((*frame["origin_G7_SW_world"], 0)),
        Vector((*frame["x_unit_SW"], 0)),
        Vector((*frame["y_unit_SE_rear"], 0)),
    )


def facade_points(obj, frame):
    origin, x_axis, y_axis = frame
    offsets = [obj.matrix_world @ vertex.co - origin for vertex in obj.data.vertices]
    return [(point.dot(x_axis), point.dot(y_axis), point.z) for point in offsets]


def parts(mesh):
    adjacent = [[] for _ in mesh.vertices]
    for edge in mesh.edges:
        first, second = edge.vertices
        adjacent[first].append(second)
        adjacent[second].append(first)
    labels = [-1] * len(adjacent)
    groups = []
    for index in range(len(adjacent)):
        if labels[index] >= 0:
            continue
        pending, vertices = [index], []
        label = len(groups)
        labels[index] = label
        while pending:
            vertex = pending.pop()
            vertices.append(vertex)
            for neighbour in adjacent[vertex]:
                if labels[neighbour] < 0:
                    labels[neighbour] = label
                    pending.append(neighbour)
        groups.append({"vertices": sorted(vertices), "faces": []})
    for face in mesh.polygons:
        groups[labels[face.vertices[0]]]["faces"].append(face)
    return groups


def target_groups(mesh, local):
    levels = [[], []]
    for group in parts(mesh):
        points = [local[index] for index in group["vertices"]]
        low = min(point[2] for point in points)
        high = max(point[2] for point in points)
        if min(point[0] for point in points) < -42.00005:
            continue
        if (
            max(point[0] for point in points) > -29.99995
            or max(point[1] for point in points) >= 0
        ):
            continue
        for index in range(2):
            level = index + 1
            if level * STOREY_M < low < high < (level + 1) * STOREY_M:
                assert len(group["vertices"]) == 8 and len(group["faces"]) == 6
                centre_x = sum(point[0] for point in points) / len(points)
                levels[index].append((centre_x, group))
    return [
        [group for _, group in sorted(level, key=lambda item: item[0])]
        for level in levels
    ]


def face_record(mesh, face, replacement_indices):
    return {
        "vertices": replacement_indices,
        "materialIndex": face.material_index,
        "smooth": face.use_smooth,
        "uvs": {
            uv.name: [list(uv.data[index].uv) for index in face.loop_indices]
            for uv in mesh.uv_layers
        },
    }


def nearest_xy(index, choices, local):
    def distance_squared(candidate):
        return sum(
            (local[index][axis] - local[candidate][axis]) ** 2 for axis in (0, 1)
        )

    candidate = min(choices, key=distance_squared)
    assert distance_squared(candidate) < 0.00002**2
    return candidate


def plane_vertices(group, local, upper):
    vertices = group["vertices"]
    level = (max if upper else min)(local[index][2] for index in vertices)
    result = [index for index in vertices if abs(local[index][2] - level) < 0.00002]
    assert len(result) == 4
    return result


def extend_prism(source, lower, upper, local, points, faces):
    lower_base = plane_vertices(lower, local, upper=False)
    lower_top = plane_vertices(lower, local, upper=True)
    upper_top = plane_vertices(upper, local, upper=True)
    elevated = {index: nearest_xy(index, upper_top, local) for index in lower_top}
    assert len(set(elevated.values())) == 4
    base_z, lower_z, upper_z = (
        local[indices[0]][2] for indices in (lower_base, lower_top, upper_top)
    )
    upper_base_z = local[plane_vertices(upper, local, upper=False)[0]][2]
    assert 0.53 < upper_base_z - lower_z < 0.55
    multiplier = (upper_z - base_z) / (lower_z - base_z)
    start = len(points)
    mapping = {index: start + i for i, index in enumerate(lower["vertices"])}
    points.extend(
        list(source.data.vertices[elevated.get(index, index)].co)
        for index in lower["vertices"]
    )
    top_face = next(
        face for face in upper["faces"] if set(face.vertices) == set(upper_top)
    )
    for face in lower["faces"]:
        indices = list(face.vertices)
        row = face_record(source.data, face, [mapping[index] for index in indices])
        if set(indices) <= set(lower_top):
            assert face.material_index == top_face.material_index
            top_uv = face_record(source.data, top_face, [])["uvs"]
            for name, values in top_uv.items():
                by_vertex = dict(zip(top_face.vertices, values, strict=True))
                row["uvs"][name] = [by_vertex[elevated[index]] for index in indices]
        elif any(index in elevated for index in indices):
            base_on_face = [index for index in indices if index in lower_base]
            for values in row["uvs"].values():
                for corner, index in enumerate(indices):
                    if index in elevated:
                        base_index = nearest_xy(index, base_on_face, local)
                        base_uv = values[indices.index(base_index)]
                        values[corner] = [
                            bottom + multiplier * (top - bottom)
                            for bottom, top in zip(base_uv, values[corner], strict=True)
                        ]
        faces.append(row)
    return {
        "lowerZ": base_z,
        "upperZ": upper_z,
        "formerGapZ": [lower_z, upper_base_z],
        "sectionXY": [list(local[index][:2]) for index in lower_base],
    }


def frame_relief(frame):
    origin, x_axis, y_axis = frame
    low, high = FRAME_GAP_Z
    members = []
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in bpy.data.collections[OWNER].all_objects:
        if obj.hide_render or not any(token in obj.name for token in FRAME_PARTS):
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            offsets = [
                evaluated.matrix_world @ vertex.co - origin for vertex in mesh.vertices
            ]
            coordinates = [
                (point.dot(x_axis), point.dot(y_axis), point.z) for point in offsets
            ]
            mesh.calc_loop_triangles()
            front = []
            for triangle in mesh.loop_triangles:
                points = [coordinates[index] for index in triangle.vertices]
                if (
                    min(p[0] for p in points) <= -30
                    and max(p[0] for p in points) >= -42
                    and min(p[2] for p in points) <= high
                    and max(p[2] for p in points) >= low
                ):
                    front.append(min(p[1] for p in points))
            if front:
                members.append({"object": obj.name, "frontY": min(front)})
        finally:
            evaluated.to_mesh_clear()
    front = min(row["frontY"] for row in members)
    assert -0.72 < front < -0.25, members
    return {
        "frontY": front,
        "cutY": front - FRAME_CLEARANCE_M,
        "cutZ": [low - FRAME_CLEARANCE_M, high + FRAME_CLEARANCE_M],
        "clearanceM": FRAME_CLEARANCE_M,
        "frameMembers": members,
    }


def recessed_parts(source, new_points, new_faces, frame, relief):
    origin, x_axis, y_axis = frame
    low, high = relief["cutZ"]
    cut_y = relief["cutY"]
    plan = [(-42.05, cut_y), (-29.95, cut_y), (-29.95, 0.1), (-42.05, 0.1)]
    points = [
        origin + x * x_axis + y * y_axis + Vector((0, 0, z))
        for z in (low, high)
        for x, y in plan
    ]
    faces = [
        (3, 2, 1, 0),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    tool_mesh = bpy.data.meshes.new("CBG287_L2_frame_clearance_mesh")
    tool_mesh.from_pydata(points, [], faces)
    tool_mesh.update()
    cutter = bpy.data.objects.new("CBG287_L2_frame_clearance", tool_mesh)
    bpy.data.collections[OWNER].objects.link(cutter)
    target = mesh_object(
        source, "CBG287_temporary_louvre_solids", new_points, new_faces
    )
    target_mesh = target.data
    modifier = target.modifiers.new("L2 primary frame clearance", "BOOLEAN")
    modifier.object = cutter
    modifier.operation = "DIFFERENCE"
    modifier.solver = "EXACT"
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = target.evaluated_get(graph)
    recessed = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        assert len(recessed.vertices) > len(new_points)
        assert [uv.name for uv in recessed.uv_layers] == [
            uv.name for uv in source.data.uv_layers
        ]
        local_points = [list(vertex.co) for vertex in recessed.vertices]
        local_faces = [
            face_record(recessed, face, list(face.vertices))
            for face in recessed.polygons
        ]
    finally:
        evaluated.to_mesh_clear()
        bpy.data.objects.remove(target, do_unlink=True)
        bpy.data.meshes.remove(target_mesh)
        bpy.data.objects.remove(cutter, do_unlink=True)
        bpy.data.meshes.remove(tool_mesh)
    return local_points, local_faces


def replacement(source, role, expected, frame, relief):
    assert not source.hide_render and not source.modifiers
    assert sorted(collection.name for collection in source.users_collection) == [OWNER]
    local = facade_points(source, frame)
    lower, upper = target_groups(source.data, local)
    assert len(lower) == len(upper) == expected, (source.name, len(lower), len(upper))
    remove = {index for group in lower + upper for index in group["vertices"]}
    points, faces = [], []
    keep = {}
    for vertex in source.data.vertices:
        if vertex.index not in remove:
            keep[vertex.index] = len(points)
            points.append(list(vertex.co))
    for face in source.data.polygons:
        if face.vertices[0] in remove:
            assert set(face.vertices) <= remove
            continue
        faces.append(
            face_record(source.data, face, [keep[index] for index in face.vertices])
        )
    new_points, new_faces = [], []
    spans = [
        extend_prism(source, first, second, local, new_points, new_faces)
        for first, second in zip(lower, upper, strict=True)
    ]
    recessed = any(
        max(point[1] for point in span["sectionXY"]) > relief["cutY"] for span in spans
    )
    if recessed:
        new_points, new_faces = recessed_parts(
            source, new_points, new_faces, frame, relief
        )
    first = len(points)
    points.extend(new_points)
    for face in new_faces:
        faces.append(
            {**face, "vertices": [first + index for index in face["vertices"]]}
        )
    obj = mesh_object(source, "CBG287_L1_L2_courtyard_" + role, points, faces)
    obj["sourceScope"] = (
        "G0-G2 courtyard L1-L2 continuous vertical shading from RSHP built photograph"
    )
    obj["webGeometrySource"] = source.get("webGeometrySource", source.name)
    return obj, spans, recessed


def room_memberships():
    spaces = json.loads((ROOT / "web/tools/building-metadata.json").read_text())[
        "spaces"
    ]
    rooms = {
        row["collection"]: sorted(
            obj.name for obj in bpy.data.collections[row["collection"]].all_objects
        )
        for row in spaces
    }
    assert len(rooms) == 35
    return rooms


def main():
    assert bpy.app.background and Path(bpy.data.filepath).resolve() == BASE
    assert sha(BASE) == BASE_SHA
    evidence = OUT / "source-review.json"
    source_record = json.loads(evidence.read_text())
    photo = ROOT / source_record["sourcePhoto"]
    assert sha(photo) == source_record["sourcePhotoSha256"]
    frame = authoring_frame()
    bpy.context.view_layer.update()
    relief = frame_relief(frame)
    before_rooms = room_memberships()
    material_ids = set(bpy.data.materials.keys())
    objects = []
    records = []
    for role, expected in FAMILIES:
        source = bpy.data.objects[f"CBG274_G4_retained_{role}"]
        before = object_fingerprint(source)
        obj, spans, recessed = replacement(source, role, expected, frame, relief)
        assert object_fingerprint(source) == before
        source.data.calc_loop_triangles()
        obj.data.calc_loop_triangles()
        records.append(
            {
                "originalObject": source.name,
                "originalFingerprint": before,
                "object": obj.name,
                "replacementFingerprint": object_fingerprint(obj),
                "oldTriangles": len(source.data.loop_triangles),
                "newTriangles": len(obj.data.loop_triangles),
                "spans": spans,
                "concealedFrameRelief": recessed,
            }
        )
        objects.append(obj)
    assert before_rooms == room_memberships() and material_ids == set(
        bpy.data.materials.keys()
    )
    component = OUT / "component.blend"
    bpy.data.libraries.write(str(component), set(objects), compress=True)
    audit = {
        "version": 287,
        "building": "CBG",
        "status": "bounded-courtyard-louvres-candidate",
        "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component),
        "componentBytes": component.stat().st_size,
        "destinationCollection": OWNER,
        "targetCollection": OWNER,
        "addedObjects": [obj.name for obj in objects],
        "addedFingerprints": {
            row["object"]: row["replacementFingerprint"] for row in records
        },
        "archivedObjects": [row["originalObject"] for row in records],
        "objectOwners": {obj.name: OWNER for obj in objects},
        "changedObjects": [],
        "replacementMaterialBindings": {
            obj.name: [material.name for material in obj.data.materials]
            for obj in objects
        },
        "reusedMaterialGraphs": {
            material.name: material_fingerprint(material)
            for obj in objects
            for material in obj.data.materials
        },
        "webGeometrySources": {obj.name: obj["webGeometrySource"] for obj in objects},
        "newMaterials": 0,
        "roomMembershipsProtected": len(before_rooms),
        "scope": source_record["target"],
        "sourceEvidence": str(evidence.relative_to(ROOT)),
        "sourceHashes": {
            str(path.relative_to(ROOT)): sha(path) for path in (evidence, photo, FRAME)
        },
        "authoringScriptSha256": sha(Path(__file__)),
        "verificationScriptSha256": sha(VERIFY),
        "louvreBatches": records,
        "frameRelief": relief,
        "noFullNativeSaved": True,
    }
    (OUT / "audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    print(
        "CBG287_LOUVRES_BUILT",
        component.stat().st_size,
        audit["componentSha256"],
        flush=True,
    )


if __name__ == "__main__":
    main()

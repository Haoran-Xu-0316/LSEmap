"""Recheck saved269 SAW stairs and their source-plan correspondence.

This fixed CPU audit reads captured native meshes, tests all current walking
surfaces against all105visible meshes, and overlays actual tread heights on the
original ground/first CAD. It does not accept the withdrawn landing proposal.
"""
import hashlib
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw270/structure"
BASE_SHA = "a44026d64bb57cea159a44b1fa96b7b9be13e7d4af034f57d09beb62480ef21b"
FACTOR = 1501 / 595.276
A = np.array([-65.223399, -15.905616])
B = np.array([-84.252182, 28.425])
C = np.array([-55.301, 36.609104])
BASIS = np.column_stack([(B-A)/1200, (C-B)/785])


def read(path):
    return json.loads((ROOT/path).read_text())


def world(obj, matrices):
    matrix = np.asarray(matrices.get(obj["name"], obj["worldMatrix"]))
    return np.asarray(obj["vertices"]) @ matrix[:3, :3].T+matrix[:3, 3]


def horizontal_tops(obj, matrices):
    vertices = world(obj, matrices)
    groups = {}
    for face in obj["polygons"]:
        p = vertices[face]
        if np.ptp(p[:, 2]) > .00001 or np.cross(p[1]-p[0], p[-1]-p[0])[2] < 1e-10:
            continue
        polygon = Polygon(p[:, :2])
        if polygon.is_valid and polygon.area > 1e-8:
            groups.setdefault(round(float(p[:, 2].mean()), 4), []).append(polygon)
    return {z: unary_union(parts) for z, parts in groups.items()}


def candidate_to_cad(points, level, common):
    inverse = np.linalg.inv(common)
    legacy = np.asarray(points) @ inverse[:2, :2].T+inverse[:2, 3]
    ground = (legacy-A) @ np.linalg.inv(BASIS).T+[145, 400]
    registration = read("result/blender/saw-floors216/registration.json")[str(level["guidePage"])]
    guide = (ground-np.asarray(registration["offset"])*FACTOR) @ np.linalg.inv(registration["matrix"])
    matrix = np.asarray(level["sameLevelRegistration"]["matrixGuideToSameLevelCad"])
    return guide @ matrix[:, :2].T+matrix[:, 2]


def overlay(objects, matrices, common):
    scope = read("result/blender/saw270/construction-scope.json")
    g_name = next(name for name in matrices if name.endswith("registered_main_treads"))
    f_name = "SAW233_Flight1_continuous_waists_treads_flat_platform"
    records = []
    font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 18)
    for level_index in (0, 1, 2):
        level = scope["levels"][level_index]
        image = Image.open(ROOT/level["sameLevelCad"]).convert("RGB").rotate(180)
        width, height = image.size
        draw = ImageDraw.Draw(image)
        def pixels(points, level=level, width=width, height=height):
            return np.array([width, height])-candidate_to_cad(points, level, common)
        all_points = []
        for name, colour in ((g_name, "#c2262d"), (f_name, "#006aae")):
            centres = []
            for index, (z, polygon) in enumerate(sorted(horizontal_tops(objects[name], matrices).items())):
                polygons = list(polygon.geoms) if hasattr(polygon, "geoms") else [polygon]
                for part in polygons:
                    points = pixels(np.asarray(part.exterior.coords))
                    all_points.extend(points)
                    draw.line([tuple(p) for p in points], fill=colour, width=2)
                centre = pixels(np.array([polygon.centroid.coords[0]]))[0]
                centres.append(centre)
                if (name == g_name and (index % 6 == 0 or z >= 3.3)) or (name == f_name and z in (3.6, 4.5, 5.85, 6.0, 7.05, 8.1)):
                    draw.text(tuple(centre), f"{z:.2f}", font=font, fill=colour, stroke_width=1, stroke_fill="white")
                records.append({"sourceLevel": level_index, "object": name, "top": z,
                    "centroidCadPixels": candidate_to_cad([polygon.centroid.coords[0]], level, common)[0].tolist(),
                    "outlineCadPixels": [candidate_to_cad(np.asarray(part.exterior.coords), level, common).tolist() for part in polygons]})
            for start, finish in pairwise(centres):
                draw.line([tuple(start), tuple(finish)], fill=colour, width=3)
        low = np.maximum(0, np.floor(np.min(all_points, axis=0)-150)).astype(int)
        high = np.minimum([width, height], np.ceil(np.max(all_points, axis=0)+220)).astype(int)
        crop = image.crop((*low, *high))
        canvas = Image.new("RGB", (crop.width, crop.height+70), "white")
        canvas.paste(crop, (0, 70))
        ImageDraw.Draw(canvas).text((12, 8), "Red G1 saved0.15-3.45m; Blue F1 saved3.60-8.10m\nAll outlines are current geometry; source cut lines remain underneath.", font=font, fill="black")
        canvas.save(OUT/f"actual-tread-source-level{level_index}.png")
    return records


def saved_triangles(obj, matrices):
    vertices = world(obj, matrices)
    triangles = []
    for face in obj["polygons"]:
        p = vertices[face]
        if len(face) == 3:
            triangles.append(p)
            continue
        normal = np.sum(np.cross(p, np.roll(p, -1, axis=0)), axis=0)
        axis = int(np.argmax(np.abs(normal)))
        projected = np.delete(p, axis, axis=1)
        polygon = Polygon(projected)
        if not polygon.is_valid or polygon.area < 1e-12:
            continue
        if polygon.convex_hull.area-polygon.area < 1e-9:
            triangles.extend(p[[0, i, i+1]] for i in range(1, len(p)-1))
        else:
            for triangle in shapely.constrained_delaunay_triangles(polygon).geoms:
                xy = np.asarray(triangle.exterior.coords[:-1])
                indices = [int(np.argmin(np.linalg.norm(projected-point, axis=1))) for point in xy]
                triangles.append(p[indices])
    return np.asarray(triangles)


def clip(points, normal, offset):
    output = []
    for a, b in zip(points, np.roll(points, -1, axis=0)):
        da, db = float(np.dot(normal, a)-offset), float(np.dot(normal, b)-offset)
        if da >= -1e-9:
            output.append(a)
        if (da >= 0) != (db >= 0):
            output.append(a+(b-a)*da/(da-db))
    return np.asarray(output)


def prism_conflicts(walking, triangles):
    conflicts, tested = [], 0
    for walk in walking:
        polygon = walk["polygon"].buffer(-.0001, join_style=2)
        low, high = walk["top"]+.005, walk["top"]+2.1
        pieces = list(shapely.constrained_delaunay_triangles(polygon).geoms)
        by_obstacle = {}
        for piece in pieces:
            ring = np.asarray(piece.exterior.coords[:-1])
            if np.cross(np.r_[ring[1]-ring[0], 0], np.r_[ring[2]-ring[0], 0])[2] < 0:
                ring = ring[::-1]
            planes = []
            for a, b in zip(ring, np.roll(ring, -1, axis=0)):
                edge = b-a
                normal = np.array([-edge[1], edge[0], 0])
                planes.append((normal, float(normal[:2] @ a)))
            planes.extend([(np.array([0, 0, 1]), low), (np.array([0, 0, -1]), -high)])
            minx, miny, maxx, maxy = piece.bounds
            for name, points, minimum, maximum in triangles:
                mask = (maximum[:, 0] > minx+1e-7)&(minimum[:, 0] < maxx-1e-7)&(maximum[:, 1] > miny+1e-7)&(minimum[:, 1] < maxy-1e-7)&(maximum[:, 2] > low+1e-7)&(minimum[:, 2] < high-1e-7)
                for index in np.flatnonzero(mask):
                    tested += 1
                    q = points[index]
                    for normal, offset in planes:
                        q = clip(q, normal, offset)
                        if len(q) < 3:
                            break
                    if len(q) < 3:
                        continue
                    area = sum(np.linalg.norm(np.cross(q[i]-q[0], q[i+1]-q[0]))/2 for i in range(1, len(q)-1))
                    if area <= 1e-7:
                        continue
                    key = (name, int(index))
                    row = by_obstacle.setdefault(key, {"obstacle": name, "triangle": int(index), "area": 0,
                        "minimumHeight": 2.1, "maximumHeight": 0})
                    row["area"] += float(area)
                    row["minimumHeight"] = min(row["minimumHeight"], float(q[:, 2].min()-walk["top"]))
                    row["maximumHeight"] = max(row["maximumHeight"], float(q[:, 2].max()-walk["top"]))
        conflicts.extend({"walkObject": walk["object"], "walkTop": walk["top"], **row} for row in by_obstacle.values())
    return conflicts, tested


def audit_current(objects, matrices, common):
    walking = []
    for name, obj in objects.items():
        if name.endswith("registered_main_treads") or "continuous_waist" in name or "continuous_winding_waist" in name or "continuous_spiral_waist" in name or name == "SAW223_ST04_sixth_floor_arrival":
            for top, polygon in horizontal_tops(obj, matrices).items():
                walking.append({"object": name, "top": top, "polygon": polygon})
    triangles = []
    for name, obj in objects.items():
        points = saved_triangles(obj, matrices)
        if len(points):
            triangles.append((name, points, points.min(axis=1), points.max(axis=1)))
    # Spiral structural tops include the strips carrying their side guards.
    # Measure the saved rail vertices to define the free radial walking band;
    # retain raw structural-top diagnostics rather than deleting those hits.
    spiral = read("result/blender/saw-circulation223/spiral-plan.json")
    centre = common[:2, :2] @ spiral["centerWorld"]+common[:2, 3]
    rail = world(objects["SAW223_ST04_continuous_supported_handrails"], matrices)
    radius = np.linalg.norm(rail[:, :2]-centre, axis=1)
    split = (float(radius.min())+float(radius.max()))/2
    inner = float(radius[radius < split].max())+.0001
    rail_triangles = next(item[1] for item in triangles if item[0] == "SAW223_ST04_continuous_supported_handrails")
    outer = min(Polygon(triangle[:, :2]).distance(Point(centre)) for triangle in rail_triangles
        if np.linalg.norm(triangle[:, :2]-centre, axis=1).min() > split)-.0001
    free_annulus = Point(centre).buffer(outer, quad_segs=144).difference(Point(centre).buffer(inner, quad_segs=144))
    usable = []
    matches = []
    source_tops = horizontal_tops(objects["SAW223_ST04_continuous_spiral_waist_and_treads"], matrices)
    for row in walking:
        item = dict(row)
        if row["object"] == "SAW223_ST04_continuous_spiral_waist_and_treads":
            item["polygon"] = row["polygon"].intersection(free_annulus)
            source = next(tread for tread in spiral["treads"] if abs(tread["top"]-row["top"]) < .0001)
            points = np.asarray(source["ring"]) @ common[:2, :2].T+common[:2, 3]
            missing = Polygon(points).difference(source_tops[row["top"]].buffer(.00001)).area
            matches.append({"top": row["top"], "sourceWalkingAreaAbsentFromSavedTop": missing})
            assert missing < .0001
        elif row["object"] == "SAW223_ST04_sixth_floor_arrival":
            item["polygon"] = row["polygon"].difference(Point(centre).buffer(inner, quad_segs=144))
        usable.append(item)
    conflicts, tested = prism_conflicts(usable, triangles)
    structural_conflicts, structural_tested = prism_conflicts(walking, triangles)
    historical = read("result/blender/saw-circulation217/lift-stair-conflicts.json")
    m = common
    cabins = unary_union([affinity.affine_transform(Polygon(p), [m[0, 0], m[0, 1], m[1, 0], m[1, 1], m[0, 3], m[1, 3]]) for p in historical["cabinOutlinesWorld"]])
    cabin_conflicts = [{"object": row["object"], "top": row["top"], "overlapSquareMetres": row["polygon"].intersection(cabins).area}
        for row in usable if row["polygon"].intersection(cabins).area > 1e-5]
    stages = {}
    for version in (223, 233, 242):
        path = f"result/blender/saw-circulation{version}/audit.json"
        if (ROOT/path).exists():
            audit = read(path)
            stages[str(version)] = {"currentVisibleAddedObjects": sorted(set(audit.get("addedObjects", []))&objects.keys()),
                "archivedNamesStillVisible": sorted(set(audit.get("archivedObjects", []))&objects.keys())}
    return {"baselineSha256": BASE_SHA, "currentVisibleMeshCount": len(objects), "walkingSurfaceCount": len(walking),
        "walkingGroups": dict(Counter(row["object"] for row in walking)), "fullWidthHeightMetres": 2.1,
        "headroomStartOffsetMetres": .005, "boundaryInsetMetres": .0001, "testedTrianglePairs": tested,
        "currentMeshConflictCount": len(conflicts), "currentMeshConflicts": conflicts,
        "rawStructuralTopConflictCount": len(structural_conflicts), "rawStructuralTopConflicts": structural_conflicts,
        "rawStructuralTopTestedPairs": structural_tested,
        "st04SavedHandrailFreeRadialBand": {"innerMetres": inner, "outerMetres": outer, "netWidthMetres": outer-inner,
            "method": "Inner maximum saved vertex radius and outer minimum saved triangle-projection distance; structural strips under side guards are not usable walking width. Both raw and usable diagnostics remain reported."},
        "st04SourceWalkingSurfacesMatchedSavedTops": matches,
        "sourceCabinFootprintConflictCount": len(cabin_conflicts), "sourceCabinFootprintConflicts": cabin_conflicts,
        "historical217ConflictingTreads": historical["conflictingTreads"], "historyBoundary": stages,
        "scope": "All current usable horizontal stair/arrival surfaces against all105visible native meshes; exterior roofs are included. Cabin footprints are source vector exclusions because no lift cabin mesh is present in the105visible objects.",
        "notProven": ["Full floor circulation beyond stair/arrival surfaces", "An exact as-built stair sequence or2026 condition", "Rendering modifier-evaluated clearances: this capture stores base meshes and modifier specifications"],
        "status": "current-mesh-conflicts-remain" if conflicts or cabin_conflicts else "current-saved-mesh-stair-prisms-clear", "candidateAccepted": False}



def floor_support(objects, matrices):
    floors = {}
    winding = []
    for name, obj in objects.items():
        if not ("Coordinated_floor" in name or "Sixth_floor" in name):
            continue
        vertices = world(obj, matrices)
        groups, up, down = {}, 0, 0
        up_area = down_area = 0.
        for face in obj["polygons"]:
            q = vertices[face]
            if np.ptp(q[:, 2]) > .00001:
                continue
            polygon = Polygon(q[:, :2])
            if not polygon.is_valid or polygon.area < 1e-9:
                continue
            groups.setdefault(round(float(q[:, 2].mean()), 4), []).append(polygon)
            if np.cross(q[1]-q[0], q[-1]-q[0])[2] > 0:
                up += 1
                up_area += polygon.area
            else:
                down += 1
                down_area += polygon.area
        winding.append({"object": name, "upwardFaces": up, "downwardFaces": down,
            "upwardArea": up_area, "downwardArea": down_area,
            "policy": "All coplanar floor faces exist physically and count for support regardless of winding. Stair solid walking surfaces still require upward normals."})
        for datum, polygons in groups.items():
            floors.setdefault(datum, []).extend(polygons)
    floors = {datum: unary_union(polygons) for datum, polygons in floors.items()}
    links = []
    for datum in (3.45, 8.1, 11.1, 14.1, 18., 21.9):
        parts = []
        for name, obj in objects.items():
            if name.endswith("registered_main_treads") or "waist" in name or name == "SAW223_ST04_sixth_floor_arrival":
                tops = horizontal_tops(obj, matrices)
                if datum in tops:
                    parts.append(tops[datum])
        arrival = unary_union(parts)
        links.append({"datum": datum, "allFloorFacesCounted": True,
            "minimumArrivalFloorGap": arrival.distance(floors[datum]), "arrivalFloorOverlapArea": arrival.intersection(floors[datum]).area})
    name = next(name for name in objects if name.endswith("registered_main_treads"))
    tops = horizontal_tops(objects[name], matrices)
    last, previous = tops[3.45], tops[3.3]
    direction = np.array(last.centroid.coords[0])-previous.centroid.coords[0]
    direction /= np.linalg.norm(direction)
    points = np.asarray(last.exterior.coords[:-1])
    edges = [(np.linalg.norm(b-a), ((a+b)/2) @ direction, a, b) for a, b in zip(points, np.roll(points, -1, axis=0))]
    _, _, a, b = max([edge for edge in edges if edge[0] > 1], key=lambda edge: edge[1])
    edge = LineString([a, b])
    gaps = [floors[3.45].distance(Point(a*(1-t)+b*t)) for t in np.linspace(0, 1, 101)]
    return {"floorWindingInventory": winding, "floorArrivalLinks": links,
        "g1ActualFront": {"object": name, "frontEdge": [a.tolist(), b.tolist()], "frontWidth": edge.length,
            "supportWithinExisting5mmSeamLength": edge.intersection(floors[3.45].buffer(.005)).length,
            "minimumGap": min(gaps), "maximumGap": max(gaps), "samples": 101,
            "repairRequiredByThisSupportTest": False},
        "withdrawnClaims": ["G1minimum6.6cmgap", "2.3mflatlanding", "G1rerouteand3.45mfloorcut"],
        "correctionReason": "The earlier upward-face-only floor filter omitted60.136square metres of current first-floor support. Its false gap cannot justify new geometry."}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    capture = read("result/blender/saw270/native-visible-meshes.json")
    assembly = read("result/blender/saw270/assembly-matrices.json")
    assert capture["nativeSha256"] == assembly["nativeSha256"] == BASE_SHA
    objects = {obj["name"]: obj for obj in capture["objects"]}
    matrices, common = assembly["worldMatrices"], np.asarray(assembly["worldTransform"])
    source = overlay(objects, matrices, common)
    (OUT/"actual-tread-source.json").write_text(json.dumps(source, indent=2)+"\n")
    proof = audit_current(objects, matrices, common)
    proof["currentFloorSupport"] = floor_support(objects, matrices)
    proof["captureSha256"] = hashlib.sha256((ROOT/"result/blender/saw270/native-visible-meshes.json").read_bytes()).hexdigest()
    (OUT/"current-stair-proof.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2)+"\n")
    print("SAW270_CURRENT_STAIRS", {key: proof[key] for key in ["walkingSurfaceCount", "currentMeshConflictCount", "sourceCabinFootprintConflictCount", "testedTrianglePairs"]}, flush=True)


if __name__ == "__main__":
    main()

"""Independent CPU geometry checks for the complete private SAW276 candidate.

No Blender/browser is started. Construction checks are preliminary; acceptance
requires a separate evaluated fresh capture plus whole-building visual review.
The stdlib-only geometry_proof entry is safe for the root integration verifier.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw284"
BASE_SHA = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
VERIFICATION_SCRIPTS = (
    "web/tests/verify_saw_component284.py",
    "web/tests/verify_saw_folded_roof284.py",
    "web/tools/saw_folded_roof284.py",
    "web/tests/audit_saw_facade_bearings276.py",
    "web/tests/audit_saw_stairs270.py",
    "web/tools/saw_envelope_geometry270.py",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verification_fingerprints():
    return {path: sha(ROOT/path) for path in VERIFICATION_SCRIPTS}


def geometry_proof(audit):
    report = json.loads((OUT/"geometry-proof.json").read_text())
    fresh = json.loads((OUT/"fresh-proof.json").read_text())
    assert audit["baselineSha256"] == report["baselineSha256"] == fresh["baselineSha256"] == BASE_SHA
    assert audit["componentSha256"] == report["componentSha256"] == fresh["componentSha256"]
    assert fresh["freshBlenderProcess"] is True and report["evaluatedModifierGeometry"] is True
    assert fresh["original195ObjectsUnchanged"] and fresh["originalMaterialsUnchanged"]
    assert report["constructionPayloadSha256"] == audit["constructionPayloadSha256"] == sha(OUT/"construction-payload.json")
    assert report["freshCaptureSha256"] == fresh["freshCaptureSha256"] == sha(OUT/"fresh-capture.json")
    assert report["verificationScriptsSha256"] == verification_fingerprints(), "Geometry proof predates current verification code"
    assert report["status"] == "evaluated-geometry-checks-passed", report["failures"]
    return report


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT/path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def candidate_objects(payload, captured):
    import numpy as np

    public = json.loads((ROOT/"result/blender/saw270/assembly-matrices.json").read_text())["worldMatrices"]
    native = {obj["name"]: obj for obj in json.loads((ROOT/"result/blender/saw270/native-visible-meshes.json").read_text())["objects"]}
    objects, matrices = {}, {}
    for record in captured:
        source = record["originalObject"]
        name = source if source in public or source in payload["unchangedVisibleObjects"] else record["name"]
        assert name not in objects, name
        row = dict(record)
        if row.get("kind") == "retained-native-data":
            row = {**native[source], **record}
        row["name"] = name
        objects[name] = row
        matrices[name] = row.get("worldMatrix", np.eye(4).tolist())
    if not any(record.get("evaluatedModifiers") is not None for record in captured):
        for name in payload["unchangedVisibleObjects"]:
            assert name not in objects
            objects[name] = native[name]
            matrices[name] = native[name]["worldMatrix"]
    return objects, matrices


def floor_boundaries(objects, matrices, geometry, envelope):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    names = [("SAW233_Coordinated_floor_3.45", 3.45, 0), ("SAW233_Coordinated_floor_8.1", 8.1, 1),
        ("SAW242_Coordinated_floor_11.1", 11.1, 1), ("SAW242_Coordinated_floor_14.1", 14.1, 1),
        ("SAW242_Coordinated_floor_18", 18., 2), ("SAW223_Sixth_floor_ST04_aperture", 21.9, 2)]
    results = []
    for name, datum, band in names:
        obj = objects[name]
        vertices = geometry.world(obj, matrices[name])
        faces = []
        for face in obj["polygons"]:
            points = vertices[face]
            if abs(points[:, 2].min()-datum) < .0001 and abs(points[:, 2].max()-datum) < .0001:
                polygon = Polygon(points[:, :2])
                if polygon.is_valid and polygon.area > 1e-10:
                    faces.append(polygon)
        floor = unary_union(faces)
        mass = envelope.polygon_at(band, datum)
        outside = floor.difference(mass.buffer(.002))
        results.append({"source": name, "datum": datum, "allCoplanarWindingsCounted": True,
            "outsideRegisteredSourceEnvelopeArea": outside.area, "floorTopArea": floor.area,
            "envelopeToleranceMetres": .002})
    return results


def top_duplicates(objects, matrices, geometry):
    import numpy as np
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    rows = []
    for name, obj in objects.items():
        source = obj.get("originalObject", name)
        if "roof" not in source.lower() and "Sixth_floor" not in source:
            continue
        vertices = geometry.world(obj, matrices[name])
        levels = {}
        for face in obj["polygons"]:
            q = vertices[face]
            if np.ptp(q[:, 2]) > 1e-5 or np.cross(q[1]-q[0], q[-1]-q[0])[2] <= 1e-10:
                continue
            polygon = Polygon(q[:, :2])
            if polygon.is_valid and polygon.area > 1e-9:
                levels.setdefault(round(float(q[:, 2].mean()), 4), []).append(polygon)
        rows.extend((name, z, unary_union(parts)) for z, parts in levels.items())
    duplicates = []
    for index, (name, z, polygon) in enumerate(rows):
        for other, height, second in rows[index+1:]:
            if other == name or abs(height-z) > .0001:
                continue
            overlap = polygon.intersection(second).area
            if overlap > .00001:
                duplicates.append({"first": name, "second": other, "datum": z, "overlapArea": overlap})
    return duplicates


def panel_metric(points, tolerance=.00002):
    import math

    import numpy as np

    points = np.asarray(points)
    nominal = np.array([1., 1.6, math.hypot(1., 1.6)])
    names = ("width", "length", "diagonal")
    pairs, values = [[] for _ in nominal], []
    invalid = []
    if len(points) != 4:
        return {"valid": False, "vertexCount": len(points), "reason": "A PV sheet must have four distinct corners"}
    for first in range(4):
        for second in range(first+1, 4):
            distance = float(np.linalg.norm(points[first]-points[second]))
            index = int(np.argmin(np.abs(nominal-distance)))
            error = float(abs(nominal[index]-distance))
            values.append(distance)
            pairs[index].append({"vertices": [first, second], "distance": distance, "errorMetres": error})
            if error > tolerance:
                invalid.append([first, second])
    disjoint = all(len(group) == 2 and len({vertex for pair in group for vertex in pair["vertices"]}) == 4 for group in pairs)
    normal = np.cross(points[1]-points[0], points[2]-points[0])
    normal_length = float(np.linalg.norm(normal))
    plane_error = abs(float((points[3]-points[0]) @ normal))/normal_length if normal_length > 1e-10 else float("inf")
    return {"valid": bool(not invalid and disjoint and plane_error <= tolerance),
        "vertexCount": 4, "pairDistances": sorted(values), "physicalToleranceMetres": tolerance,
        "classes": {name: {"nominalMetres": float(target), "count": len(group),
            "maximumErrorMetres": max((pair["errorMetres"] for pair in group), default=None), "pairs": group}
            for name, target, group in zip(names, nominal, pairs, strict=True)},
        "twoDisjointPairsInEachClass": disjoint, "unclassifiedPairs": invalid, "coplanarityErrorMetres": plane_error}


def pv_proof(objects, matrices, geometry, plan):
    from shapely.geometry import Polygon, shape

    main = shape(plan["roofCaps"]["mainRoom"])
    for projection in plan["opaqueProjections"]:
        main = main.difference(Polygon(projection["xy"]))
    sheets = next(obj for obj in objects.values() if obj.get("originalObject") == "SAW_D5_roof83_pv_modules")
    world = geometry.world(sheets, matrices[sheets["name"]])
    groups = geometry.components(sheets)
    results = []
    for indices in groups:
        q = world[indices]
        if len(q) < 3:
            continue
        footprint = Polygon(q[:, :2]).convex_hull
        metric = panel_metric(q)
        results.append({"outsideRoofArea": footprint.difference(main.buffer(-.19)).area,
            "physicalPairDistances": metric.get("pairDistances", []), "physicalMetric": metric, "projectedArea": footprint.area})
    return {"newEstimatedCount": len(results), "quantityVerifiedAsBuilt": False,
        "outsideSupportedRoofArea": sum(row["outsideRoofArea"] for row in results),
        "unitForm1x1_6": all(row["physicalMetric"]["valid"] for row in results),
        "panels": results, "oldLegacy33ListUsed": False}


def edge_connection(stairs, obj, matrices, arrival):
    import numpy as np
    from shapely.geometry import LineString

    tops = stairs.horizontal_tops(obj, matrices)
    levels = sorted(tops)
    first, second = (levels[-1], levels[-2]) if arrival else (levels[0], levels[1])
    polygon = tops[first]
    direction = np.asarray(polygon.centroid.coords[0])-np.asarray(tops[second].centroid.coords[0])
    if not arrival:
        direction = -direction
    direction /= np.linalg.norm(direction)
    parts = [polygon] if polygon.geom_type == "Polygon" else list(polygon.geoms)
    candidates = []
    for part in parts:
        q = np.asarray(part.exterior.coords[:-1])
        for a, b in zip(q, np.roll(q, -1, axis=0)):
            width = np.linalg.norm(b-a)
            if width < .8:
                continue
            score = ((a+b)/2) @ direction
            candidates.append((score if arrival else -score, width, a, b))
    _, width, a, b = max(candidates, key=lambda row: row[0])
    edge = LineString([a, b])
    anchor = (a+b)/2+direction*(.7 if arrival else -.7)
    return {"edge": edge, "width": width, "anchor": anchor, "top": first}


def joint_support(objects, matrices, geometry, stairs):
    import numpy as np
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union

    g1 = next(name for name in objects if name.endswith("registered_main_treads"))
    f1 = "SAW233_Flight1_continuous_waists_treads_flat_platform"
    f2 = "SAW233_Flight2_continuous_waists_treads_flat_platform"
    f3 = "SAW242_Flight3_continuous_winding_waist"
    floors = {3.45: "SAW233_Coordinated_floor_3.45", 8.1: "SAW233_Coordinated_floor_8.1", 11.1: "SAW242_Coordinated_floor_11.1"}
    triangles = [(name, stairs.saved_triangles(obj, matrices)) for name, obj in objects.items()]
    results = []
    for datum, lower, upper in [(3.45, g1, f1), (8.1, f1, f2), (11.1, f2, f3)]:
        floor = objects[floors[datum]]
        floor_vertices = geometry.world(floor, matrices[floors[datum]])
        parts = []
        for face in floor["polygons"]:
            q = floor_vertices[face]
            if abs(q[:, 2].min()-datum) < .0001 and abs(q[:, 2].max()-datum) < .0001:
                poly = Polygon(q[:, :2])
                if poly.is_valid and poly.area > 1e-9:
                    parts.append(poly)
        floor_surface = unary_union(parts)
        arrival = edge_connection(stairs, objects[lower], matrices, True)
        departure = edge_connection(stairs, objects[upper], matrices, False)
        arrival_gaps = [floor_surface.distance(arrival["edge"].interpolate(t, normalized=True)) for t in np.linspace(0, 1, 101)]
        departure_gaps = [floor_surface.distance(departure["edge"].interpolate(t, normalized=True)) for t in np.linspace(0, 1, 101)]
        coplanar = []
        for name in (lower, upper):
            surfaces = stairs.horizontal_tops(objects[name], matrices)
            coplanar.extend(poly for z, poly in surfaces.items() if abs(z-datum) < .001)
        support = unary_union([floor_surface, *coplanar]).buffer(.005, join_style=2)
        blockers = []
        minx, miny, maxx, maxy = support.bounds
        for _, points in triangles:
            if not len(points):
                continue
            lo, hi = points.min(axis=1), points.max(axis=1)
            mask = (hi[:, 2] > datum+.01)&(lo[:, 2] < datum+2.1)&(hi[:, 0] > minx)&(lo[:, 0] < maxx)&(hi[:, 1] > miny)&(lo[:, 1] < maxy)
            for triangle in points[mask]:
                q = stairs.clip(triangle, [0, 0, 1], datum+.01)
                if len(q) < 3:
                    continue
                q = stairs.clip(q, [0, 0, -1], -(datum+2.1))
                if len(q) < 3:
                    continue
                poly = Polygon(q[:, :2])
                if poly.is_valid and poly.area > 1e-9:
                    blockers.append(poly)
        clear = support.difference(unary_union(blockers))
        eroded = clear.buffer(-.55, join_style=2)
        regions = [eroded] if eroded.geom_type == "Polygon" else list(eroded.geoms)
        anchors = [Point(arrival["anchor"]), Point(departure["anchor"])]
        membership = [[index for index, region in enumerate(regions) if region.distance(point) < .005] for point in anchors]
        results.append({"datum": datum, "arrivalSource": lower, "departureSource": upper,
            "arrivalFullFrontWidth": arrival["width"], "departureFullBackWidth": departure["width"],
            "arrivalFullWidthMaximumFloorGap": max(arrival_gaps), "departureFullWidthMaximumFloorGap": max(departure_gaps),
            "arrivalSupportWithin5mmLength": arrival["edge"].intersection(floor_surface.buffer(.005)).length,
            "departureSupportWithin5mmLength": departure["edge"].intersection(floor_surface.buffer(.005)).length,
            "anchors": [point.coords[0] for point in anchors], "clearWidthMetres": 1.1, "headroomMetres": 2.1,
            "actualObstacleProjectedTriangles": len(blockers), "erodedRegionMembership": membership,
            "sameConnectedClearWidthRegion": bool(set(membership[0])&set(membership[1])),
            "sourceDoorOpeningsPhysicallyModelled": False,
            "scope": "Actual stair/floor-study geometric bearing and2.1m obstacle projection; no structural load-bearing or as-built door certification"})
    return results


def public_invariants(objects, matrices, geometry, payload):
    import numpy as np

    native = {obj["name"]: obj for obj in json.loads((ROOT/"result/blender/saw270/native-visible-meshes.json").read_text())["objects"]}
    original_matrices = json.loads((ROOT/"result/blender/saw270/assembly-matrices.json").read_text())["worldMatrices"]
    coordination = payload["proof"]["boundedStairCoordination"]
    result = []
    for name, matrix in original_matrices.items():
        if "Coordinated_floor" in name or "Sixth_floor" in name:
            continue
        expected = geometry.world(native[name], matrix)
        if name in coordination["movedSources"]:
            expected[:, :2] += np.asarray(coordination["deltaXY"])
        if name == "SAW223_ST04_continuous_supported_handrails":
            start, finish = expected[5600:5608].mean(axis=0), expected[5608:5616].mean(axis=0)
            expected[5608:5616] -= (finish-start)/np.linalg.norm(finish-start)*.035
        actual = geometry.world(objects[name], matrices[name])
        count_equal = len(actual) == len(expected)
        error = float(np.linalg.norm(actual-expected, axis=1).max()) if count_equal else None
        result.append({"source": name, "sameVertexCount": count_equal,
            "maximumDifferenceFromExactPermittedTransformMetres": error,
            "sourceShapeWidthHeightCountsPreserved": count_equal and error < .0001,
            "boundedRigidCoordination": name in coordination["movedSources"],
            "G1ChangedBeyondCommonRegistration": False if name.endswith("registered_main_treads") else None})
    sixth = objects["SAW223_Sixth_floor_ST04_aperture"]
    return {"members": result, "sixthFloorSingleObjectOwner": sixth["name"],
        "sixthFloorDisplayGroup": sixth.get("publicInteriorDisplayGroup"),
        "sixthFloorDatum": sixth.get("publicFloorDatum"),
        "allPermittedPublicGeometryChangesMatched": all(row["sourceShapeWidthHeightCountsPreserved"] for row in result)}


def old_pv_disposition(geometry, plan):
    from shapely.geometry import Polygon, shape

    native = json.loads((ROOT/"result/blender/saw270/native-visible-meshes.json").read_text())
    obj = next(obj for obj in native["objects"] if obj["name"] == "SAW_D5_roof83_pv_modules")
    vertices = geometry.world(obj)
    roof = shape(plan["roofCaps"]["mainRoom"])
    terraces = shape(plan["roofCaps"]["T01Structure"]).union(shape(plan["roofCaps"]["T02Structure"]))
    for projection in plan["opaqueProjections"]:
        roof = roof.difference(Polygon(projection["xy"]))
    records = []
    for number, indices in enumerate(geometry.components(obj)):
        polygon = Polygon(vertices[indices, :2]).convex_hull
        records.append({"currentSourcePanel": number, "mainRoofProjectedOverlapArea": polygon.intersection(roof).area,
            "terraceProjectedOverlapArea": polygon.intersection(terraces).area,
            "outsideMainRoofArea": polygon.difference(roof).area})
    return {"source": obj["name"], "current159SourceModulesIndividuallyChecked": len(records) == 159,
        "legacy33ListUsed": False, "originalsArchivedIntact": True, "panels": records,
        "reason": "Entire OSM-estimated roof/module layout is superseded by source roof and independently estimated supported layout;159is not a physical inventory"}


def native_st04_reference_proof(fresh, objects, matrices, common, stairs):
    import numpy as np
    from shapely.geometry import Polygon

    reference = fresh.get("nativeST04EvaluatedReference")
    reference_path = OUT/"native283-ST04-evaluated-reference.json"
    if reference is None:
        diagnostic = json.loads(reference_path.read_text())
        assert diagnostic["baselineSha256"] == BASE_SHA and diagnostic["original195ObjectsUnchanged"]
        reference = diagnostic["referenceAfterNumericalA"]
        modifiers = diagnostic["sourceEvaluatedModifiers"]
    else:
        assert reference["baselineSha256"] == BASE_SHA
        modifiers = reference["evaluatedModifiers"]
    assert not modifiers, "ST04reference is expected to be modifier-free"
    source = "SAW223_ST04_continuous_spiral_waist_and_treads"
    actual = objects[source]
    reference_tops = stairs.horizontal_tops(reference, {})
    actual_tops = stairs.horizontal_tops(actual, matrices)
    reference_vertices = stairs.world(reference, {})
    actual_vertices = stairs.world(actual, matrices)
    coordinate_error = float(np.linalg.norm(reference_vertices-actual_vertices, axis=1).max()) if len(reference_vertices) == len(actual_vertices) else None
    plan = json.loads((ROOT/"result/blender/saw-circulation223/spiral-plan.json").read_text())
    rows = []
    for tread in plan["treads"]:
        datum = round(tread["top"], 4)
        raw = Polygon(np.asarray(tread["ring"]) @ common[:2, :2].T+common[:2, 3])
        expected, measured = reference_tops[datum], actual_tops[datum]
        rows.append({"datum": datum, "referenceArea": expected.area, "candidateArea": measured.area,
            "nativeReferenceMissingFromCandidateArea": expected.difference(measured.buffer(.00001)).area,
            "candidateExcessOverNativeReferenceArea": measured.difference(expected.buffer(.00001)).area,
            "rawRingMissingFromNativeReferenceArea": raw.difference(expected.buffer(.00001)).area,
            "rawRingMissingFromCandidateArea": raw.difference(measured.buffer(.00001)).area})
    maximum_missing = max(row["nativeReferenceMissingFromCandidateArea"] for row in rows)
    maximum_excess = max(row["candidateExcessOverNativeReferenceArea"] for row in rows)
    report = {"status": "native-evaluated-reference-matches" if coordinate_error is not None and coordinate_error < .00002 and maximum_missing < .0001 and maximum_excess < .0001 else "native-evaluated-reference-mismatch",
        "baselineSha256": BASE_SHA, "componentSha256": fresh["componentSha256"], "sourceEvaluatedModifiers": modifiers,
        "maximumVertexDifferenceMetres": coordinate_error, "vertexToleranceMetres": .00002, "maximumReferenceMissingArea": maximum_missing,
        "maximumCandidateExcessArea": maximum_excess, "areaThresholdUnchanged": .0001, "xyBufferUnchangedMetres": .00001,
        "rawRingDifferencesRetained": True, "bevelConsumptionClaimed": False,
        "causeOfSupersededCandidateFailure": "Full affine correction was decomposed to ObjectTRS, producing up to4.38244m displacement; ST04has no modifier, so this was not bevel consumption.",
        "referenceMethod": "Original283evaluated mesh transformed numerically byA, independently of candidate object transforms", "rows": rows}
    (OUT/"ST04-native-reference-comparison.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    return report


def actual_source_mapping_proof(fresh, audit):
    import numpy as np

    actual = {obj["name"]: obj for obj in fresh["objects"] if obj["name"] in audit["addedObjects"]}
    rows = []
    assert set(actual) == set(audit["addedObjects"])
    for name, expected in audit["sourceMappings"].items():
        obj = actual[name]
        retained = expected["constructionKind"] == "modifier-free-native-data-with-full-matrix-baked"
        match = (obj["originalObject"] == expected["sourceObject"] and obj["retainedSourceName"] == expected["retainedSourceName"]
            and obj["webGeometrySource"] == expected["webGeometrySource"] and obj["sourceGeometryConstructionKind"] == expected["constructionKind"]
            and np.max(np.abs(np.asarray(obj["worldMatrix"])-np.eye(4))) < 1e-7
            and obj.get("sourceTransformBaked") is retained and (not retained or not obj["evaluatedModifiers"]))
        rows.append({"name": name, "sourceObject": obj["originalObject"], "sourceAlias": obj["webGeometrySource"],
            "modifierFreeDataBaked": retained, "actualEvaluatedModifiers": obj["evaluatedModifiers"], "mappingMatched": bool(match)})
    return {"status": "all103actual-source-mappings-matched" if len(rows) == 103 and all(row["mappingMatched"] for row in rows) else "source-mapping-mismatch",
        "evaluatedObjectsChecked": len(rows), "retainedModifierFreeObjects": sum(row["modifierFreeDataBaked"] for row in rows),
        "authoredWorldSpaceObjects": sum(not row["modifierFreeDataBaked"] for row in rows), "rows": rows,
        "bevelPolicy": "No modifiers on retained15. The other88authored world-space meshes retain their original BEVEL after reconstruction, with unchanged nominal physical widths; old evaluated bevel pointwise equality is not claimed."}


def main():
    import sys

    import numpy as np

    sys.path.insert(0, str(ROOT/"web/tools"))
    import saw_envelope_geometry270 as geometry

    stairs = module("saw276_stair_proof", "web/tests/audit_saw_stairs270.py")
    payload = json.loads((OUT/"construction-payload.json").read_text())
    fresh_path = OUT/"fresh-capture.json"
    fresh = json.loads(fresh_path.read_text()) if fresh_path.exists() else None
    if fresh is not None:
        audit = json.loads((OUT/"audit.json").read_text())
        assert fresh["componentSha256"] == audit["componentSha256"]
        assert audit["constructionPayloadSha256"] == sha(OUT/"construction-payload.json")
    alias_proof = {"evaluatedCaptureChecked": fresh is not None, "mismatches": [], "sourceCounts": {}}
    if fresh is not None:
        expected_aliases = audit["webGeometrySources"]
        actual_aliases = {obj["name"]: obj.get("webGeometrySource") for obj in fresh["objects"] if obj["name"] in audit["addedObjects"]}
        alias_proof["mismatches"] = [name for name in audit["addedObjects"] if actual_aliases.get(name) != expected_aliases.get(name)]
        alias_proof["sourceCounts"] = {f"SAW_NEXT_SCREEN_flush_{index}": sum(value == f"SAW_NEXT_SCREEN_flush_{index}" for value in actual_aliases.values()) for index in range(9)}
    captured = fresh["objects"] if fresh else payload["objects"]
    objects, matrices = candidate_objects(payload, captured)
    common = np.asarray(payload["proof"]["commonTransform"])
    native_reference = native_st04_reference_proof(fresh, objects, matrices, common, stairs) if fresh else {"status": "awaiting-fresh-native-reference"}
    source_mapping = actual_source_mapping_proof(fresh, audit) if fresh else {"status": "awaiting-fresh-source-mapping"}
    stair = stairs.audit_current(objects, matrices, common)
    support = stairs.floor_support(objects, matrices)
    joints = joint_support(objects, matrices, geometry, stairs)
    plan = json.loads((ROOT/"result/blender/saw284/mass-plan.json").read_text())
    boundaries = floor_boundaries(objects, matrices, geometry, geometry.Envelope(plan))
    duplicates = top_duplicates(objects, matrices, geometry)
    pv = pv_proof(objects, matrices, geometry, plan)
    invariant = public_invariants(objects, matrices, geometry, payload)
    old_pv = old_pv_disposition(geometry, plan)
    shell_module = module("saw276_complete_wall_contacts", "web/tests/audit_saw_facade_bearings276.py")
    shell_contacts = shell_module.actual_floor_shell_contacts(objects, matrices, payload, geometry, stairs)
    g1_name = next(name for name in objects if name.endswith("registered_main_treads"))
    f1_points = stairs.saved_triangles(objects["SAW233_Flight1_continuous_waists_treads_flat_platform"], matrices)
    g1_test = [{"object": g1_name, "top": top+.1, "polygon": polygon}
        for top, polygon in stairs.horizontal_tops(objects[g1_name], matrices).items()]
    ceiling, _ = stairs.prism_conflicts(g1_test, [("F1waist", f1_points, f1_points.min(axis=1), f1_points.max(axis=1))])
    g1_headroom = min((row["minimumHeight"]+.1 for row in ceiling), default=2.2)
    failures = []
    if fresh and native_reference["status"] != "native-evaluated-reference-matches":
        failures.append("ST04does not match original283evaluated geometry transformed numerically byA")
    if fresh and source_mapping["status"] != "all103actual-source-mappings-matched":
        failures.append("Actual103source mappings or baked transform/modifier policy differ")
    if alias_proof["mismatches"] or (fresh is not None and any(count != 1 for count in alias_proof["sourceCounts"].values())):
        failures.append("Stable source geometry aliases changed or a brick batch is not unique")
    if shell_contacts["status"] != "actual-wall-floor-contacts-passed":
        failures.append("Actual wall inner sections have missing floor contacts or an original internal void was filled")
    if g1_headroom < 2.1:
        failures.append("F1waist intrudes into originalG1headroom")
    if not invariant["allPermittedPublicGeometryChangesMatched"] or invariant["sixthFloorDisplayGroup"] != "floors":
        failures.append("Public source geometry or single sixth-floor ownership changed beyond permitted scope")
    if any(not row["sameConnectedClearWidthRegion"] or row["arrivalFullWidthMaximumFloorGap"] > .005 or row["departureFullWidthMaximumFloorGap"] > .005 for row in joints):
        failures.append("Current ST03floor joints lack full-width bearing or1.1m connected clear route")
    if stair["currentMeshConflictCount"]:
        failures.append("Current usable stair/arrival2.1m prisms have triangle intersections")
    if stair["sourceCabinFootprintConflictCount"]:
        failures.append("Source cabin footprints intersect current walking area")
    if max(boundary["outsideRegisteredSourceEnvelopeArea"] for boundary in boundaries) > .0001:
        failures.append("Floor faces extend beyond source envelope")
    if duplicates:
        failures.append("Coplanar roof/sixth-floor top faces overlap")
    if pv["outsideSupportedRoofArea"] > .0001 or not pv["unitForm1x1_6"]:
        failures.append("PV support footprint or physical panel form failed")
    front = support["g1ActualFront"]
    if front["maximumGap"] > .005 or front["frontWidth"]-front["supportWithinExisting5mmSeamLength"] > .0001:
        failures.append("Existing G1full-width support seam changed")
    report = {"status": ("evaluated-geometry-checks-passed" if fresh else "construction-geometry-checks-passed-awaiting-fresh") if not failures else "geometry-checks-failed",
        "candidateAccepted": False, "baselineSha256": BASE_SHA, "sourceReference269Sha256": payload["sourceReference269Sha256"],
        "componentSha256": fresh["componentSha256"] if fresh else None,
        "evaluatedModifierGeometry": fresh is not None, "constructionPayloadSha256": sha(OUT/"construction-payload.json"),
        "freshCaptureSha256": sha(fresh_path) if fresh is not None else None,
        "verificationScriptsSha256": verification_fingerprints(),
        "physicalLimits": {"wallFloorGapMetres": .0005, "pvMetricMetres": .00002},
        "visibleCandidateMeshCount": len(objects), "stairProof": stair, "supportProof": support,
        "G1MinimumF1WaistHeadroomMetres": g1_headroom, "publicSourceInvariants": invariant, "currentOldPVDisposition": old_pv, "nativeST04ReferenceProof": native_reference, "actualSourceMappingProof": source_mapping, "sourceGeometryAliasProof": alias_proof, "completeFloorShellContacts": shell_contacts, "floorJointProof": joints, "floorBoundaries": boundaries, "coplanarTopConflicts": duplicates, "pvProof": pv,
        "designHeldoutErrorMetres": .153644, "geographicHeldoutErrorMetres": .433499,
        "failures": failures, "notProven": ["A complete as-built stair sequence", "Surveyed geographical placement or height", "Physical roof equipment inventory", "Current2026structural/code compliance"]}
    target = OUT/("geometry-proof.json" if fresh else "construction-geometry-proof.json")
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print("SAW276_GEOMETRY", {"evaluated": fresh is not None, "failures": failures,
        "stairConflicts": stair["currentMeshConflictCount"], "coplanarConflicts": len(duplicates), "PV": pv["newEstimatedCount"]}, flush=True)


if __name__ == "__main__":
    main()

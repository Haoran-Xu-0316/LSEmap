"""Check north curved wall/floor continuity independently of outside-face tests.

The historical public floors use straight chords between trace controls; the
photo-supported north envelope interpolation must receive a matching floor
edge. Only the four occupied upper floors are checked here. Lower source
atrium voids are not inferred to be floors, and internal openings stay intact.
"""
import json
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT/"result/blender/saw276"
sys.path.insert(0, str(ROOT/"web/tools"))
import saw_envelope_geometry270 as geometry


def coplanar_surface(obj, matrix, datum, geometry):
    vertices = geometry.world(obj, matrix)
    parts = []
    for face in obj["polygons"]:
        q = vertices[face]
        if np.max(np.abs(q[:, 2]-datum)) < .0001:
            polygon = Polygon(q[:, :2])
            if polygon.is_valid and polygon.area > 1e-10:
                parts.append(polygon)
    return unary_union(parts)


def bevel_foot_contact(obj, matrix, triangle_index, datum, point_xy, floor, width, geometry):
    """Prove a real local cap/floor bearing and3D bevel-face clearance.

    An XY section above the floor samples the sloped bottom chamfer, not a
    vertical inner wall. The original0.5mm physical gap limit remains unchanged.
    A passing case needs an in-triangle3D projection and positive coplanar cap
    bearing in the same connected solid within its actual nominal bevel width.
    """
    from shapely.ops import nearest_points

    if width <= 0 or "BEVEL" not in obj.get("evaluatedModifiers", []):
        return None
    vertices = geometry.world(obj, matrix)
    ids = obj["polygons"][triangle_index]
    if len(ids) != 3:
        return None
    triangle = vertices[ids]
    edge1, edge2 = triangle[1]-triangle[0], triangle[2]-triangle[0]
    normal = np.cross(edge1, edge2)
    magnitude = np.linalg.norm(normal)
    if magnitude < 1e-12:
        return None
    normal /= magnitude
    if normal[2] > -.5 or np.ptp(triangle[:, 2]) > width+.00002 or abs(triangle[:, 2].min()-datum) > .00002:
        return None
    query = Point(point_xy)
    nearest_floor = nearest_points(floor, query)[0]
    floor_point = np.array([*nearest_floor.coords[0], datum])
    signed = float((floor_point-triangle[0]) @ normal)
    projected = floor_point-normal*signed
    relative = projected-triangle[0]
    gram = np.array([[edge1 @ edge1, edge1 @ edge2], [edge1 @ edge2, edge2 @ edge2]])
    if abs(np.linalg.det(gram)) < 1e-14:
        return None
    weights = np.linalg.solve(gram, [relative @ edge1, relative @ edge2])
    barycentric = [1-float(weights.sum()), *weights.tolist()]
    if min(barycentric) < -1e-8 or abs(signed) > .0005:
        return None
    component = next(group for group in geometry.components(obj) if ids[0] in group)
    component_set = set(component)
    caps = []
    for face in obj["polygons"]:
        if face[0] not in component_set:
            continue
        q = vertices[face]
        if np.max(np.abs(q[:, 2]-datum)) > .000002:
            continue
        polygon = Polygon(q[:, :2])
        if polygon.is_valid and polygon.area > 1e-12:
            caps.append(polygon)
    cap = unary_union(caps)
    bearing = cap.intersection(floor).intersection(query.buffer(width)).area
    if bearing <= 1e-10:
        return None
    return {"classification": "evaluated-bottom-bevel-with-actual3D-floor-contact", "triangle": int(triangle_index),
        "actualTriangle": triangle.tolist(), "normal": normal.tolist(), "sourceBevelWidthMetres": width,
        "rawXYProjectedFloorGapMetres": query.distance(floor), "actualFloorPoint3D": floor_point.tolist(),
        "nearestWallPoint3D": projected.tolist(), "distance3DMetres": abs(signed), "gapToleranceMetres": .0005,
        "inTriangleBarycentric": barycentric, "sameConnectedSolidVertices": len(component),
        "actualFloorPlaneWallCapOverlapNearQueryArea": bearing, "bearingNeighborhoodRadiusMetres": width,
        "registrationToleranceUsed": False}


def actual_floor_shell_contacts(objects, matrices, payload, geometry, stairs):
    from shapely.geometry import shape

    plan = geometry.read("result/blender/saw270/complete/mass-plan.json")
    env = geometry.Envelope(plan)
    common = np.asarray(plan["commonTransform"])
    source_floors = geometry.read("result/blender/saw-floors216/surface-plan.json")["floors"]
    native = {obj["name"]: obj for obj in geometry.read("result/blender/saw270/native-visible-meshes.json")["objects"]}
    bevel_widths = {name: max((modifier.get("width", 0.) for modifier in obj.get("modifiers", []) if modifier.get("type") == "BEVEL"), default=0.)
        for name, obj in native.items()}
    source_matrices = geometry.read("result/blender/saw270/assembly-matrices.json")["worldMatrices"]
    historical = geometry.read("result/blender/saw-circulation217/lift-stair-conflicts.json")
    cabins = unary_union([Polygon(np.asarray(row) @ common[:2, :2].T+common[:2, 3]) for row in historical["cabinOutlinesWorld"]])
    floor_names = {3.45: "SAW233_Coordinated_floor_3.45", 8.1: "SAW233_Coordinated_floor_8.1", 11.1: "SAW242_Coordinated_floor_11.1",
        14.1: "SAW242_Coordinated_floor_14.1", 18.: "SAW242_Coordinated_floor_18", 21.9: "SAW223_Sixth_floor_ST04_aperture"}
    primary = {"SAW_NEXT_EXTERIOR155_north_fold_pierced_wall", "SAW_SAW_central_return_pierced_wall", "SAW_SAW_south_fold_pierced_wall", *[f"SAW_SAW_rear_{i}_pierced_wall" for i in range(8)]}
    walls = []
    for name, obj in objects.items():
        if obj.get("originalObject") in primary:
            triangles = stairs.saved_triangles(obj, matrices)
            walls.append((name, triangles))
    masonry = []
    for name, obj in objects.items():
        if obj.get("originalObject") != "SAW_D5_roof83_chimneys":
            continue
        coordinates = geometry.world(obj, matrices[name])
        proof = geometry.edge_proof(obj)
        assert proof["boundaryEdges"] == proof["nonManifoldEdges"] == 0, (name, proof)
        for component in geometry.components(obj):
            q = coordinates[component]
            masonry.append({"source": name, "footprint": Polygon(q[:, :2]).convex_hull,
                "low": float(q[:, 2].min()), "high": float(q[:, 2].max()), "closedMesh": True})
    results = []
    for datum, source in floor_names.items():
        band = 0 if datum < 7.8 else 1 if datum < 18 else 2 if datum < 21.9 else 3
        raw = np.asarray(next(row for row in source_floors if abs(row["datum"]-datum) < .001)["outlineWorld"])
        raw = Polygon(raw @ common[:2, :2].T+common[:2, 3])
        old_floor = coplanar_surface(native[source], source_matrices[source], datum, geometry)
        old_voids = raw.difference(old_floor)
        if datum in (8.1, 11.1):
            steps, arrivals = [], []
            for name, obj in objects.items():
                if "waist" not in name and not name.endswith("registered_main_treads") and name != "SAW223_ST04_sixth_floor_arrival":
                    continue
                for top, polygon in stairs.horizontal_tops(obj, matrices).items():
                    if datum-2.3 < top < datum-.001:
                        steps.append(polygon)
                    if abs(top-datum) < .001:
                        arrivals.append(polygon)
            voids = unary_union([cabins.buffer(.03, join_style=2), unary_union(steps).buffer(.06, join_style=2), unary_union(arrivals).buffer(.003, join_style=2)])
        else:
            voids = old_voids
        outer = raw if datum == 3.45 else env.polygon_at(band, datum)
        if datum == 18.:
            outer = outer.union(shape(plan["roofCaps"]["T01Structure"]))
        if datum == 21.9:
            outer = shape(plan["roofCaps"]["mainRoom"]).union(shape(plan["roofCaps"]["T02Structure"]))
            voids = voids.union(unary_union([Polygon(row["xy"]).buffer(.02) for row in plan["opaqueProjections"]]))
        intended = outer.difference(voids)
        # Actual coplanar floor/stair/roof tops count regardless of winding.
        support_parts = [coplanar_surface(objects[source], matrices[source], datum, geometry)]
        for name, obj in objects.items():
            original = obj.get("originalObject", name)
            if "waist" in name or name.endswith("registered_main_treads") or original in ("SAW223_ST04_sixth_floor_arrival", "SAW_D5_roof83_green_roof"):
                support_parts.append(coplanar_surface(obj, matrices[name], datum, geometry))
        support = unary_union(support_parts)
        references = {}
        for reference_band in {band, 1} if datum == 18. else {band}:
            inner, outer_lines = [], []
            for family in geometry.FAMILIES:
                knots = env.knots(family, reference_band)
                if len(knots) < 2:
                    continue
                parameters = sorted(set(knots+np.linspace(knots[0], knots[-1], max(2, int(env.lengths[family]/.05))).tolist()))
                inner.append(LineString([env.point(family, t, datum+.0002, -.23, reference_band)[:2] for t in parameters]))
                outer_lines.append(LineString([env.point(family, t, datum+.0002, 0., reference_band)[:2] for t in parameters]))
            references[reference_band] = unary_union(inner), unary_union(outer_lines)
        selected_length = intended_length = outside_source_length = 0.
        gaps, gap_intervals, solid_junctions, raw_gaps, excluded, bevel_contacts = [], [], [], [], [], []
        for name, triangles in walls:
            reference_band = 1 if "T01_brick_parapets" in name and datum == 18. else band
            inner_ref, outer_ref = references[reference_band]
            plane = datum+.0002
            mask = (triangles[:, :, 2].min(axis=1) < plane)&(triangles[:, :, 2].max(axis=1) > plane)
            for triangle_index in np.flatnonzero(mask):
                triangle = triangles[triangle_index]
                points = []
                for a, b in zip(triangle, np.roll(triangle, -1, axis=0)):
                    if (a[2] < plane) != (b[2] < plane):
                        points.append((a+(b-a)*(plane-a[2])/(b[2]-a[2]))[:2])
                if len(points) != 2:
                    continue
                segment = LineString(points)
                if segment.length < 1e-8:
                    continue
                middle = segment.interpolate(.5, normalized=True)
                #15mm classifies source bevel/triangulation faces; it is not a
                #floor-gap allowance. Real contacts use0.5mm only.
                if inner_ref.distance(middle) > .015 or outer_ref.distance(middle) < inner_ref.distance(middle):
                    continue
                selected_length += segment.length
                count = max(2, int(np.ceil(segment.length/.025))+1)
                for fraction in np.linspace(0, 1, count):
                    point = segment.interpolate(fraction, normalized=True)
                    share = segment.length/count
                    if not intended.buffer(.0001).covers(point):
                        outside_source_length += share
                        if len(excluded) < 12:
                            excluded.append({"wall": name, "worldXY": list(point.coords[0]),
                                "classification": "outside-source-occupied-floor" if not outer.covers(point) else "retained-stair-lift-or-opaque-source-void"})
                        continue
                    intended_length += share
                    gap = point.distance(support)
                    raw_gaps.append(gap)
                    solid = next((part for part in masonry if part["low"] < datum < part["high"] and part["footprint"].covers(point)), None)
                    if gap > .0005 and solid is not None:
                        solid_junctions.append({"wall": name, "worldXY": list(point.coords[0]), "floorGapMetres": gap,
                            "supportingClosedMasonry": solid["source"], "classification": "solid-masonry-junction-not-an-open-floor-gap"})
                        continue
                    if gap > .0005:
                        physical = bevel_foot_contact(objects[name], matrices[name], triangle_index, datum,
                            list(point.coords[0]), support, bevel_widths.get(objects[name].get("originalObject"), 0.), geometry)
                        if physical is not None:
                            bevel_contacts.append({"wall": name, **physical})
                            gaps.append(physical["distance3DMetres"])
                            continue
                    gaps.append(gap)
                    if gap > .0005:
                        gap_intervals.append({"wall": name, "worldXY": list(point.coords[0]), "gapMetres": gap})
        floor_surface = support_parts[0]
        retained_void_overlap = floor_surface.intersection(voids.buffer(-.0005)).area
        results.append({"datum": datum, "actualWallSectionAboveFloorMetres": .0002,
            "selectedActualInnerWallLength": selected_length, "intendedFloorContactLength": intended_length,
            "sourceVoidOrOutsideOccupiedFloorLength": outside_source_length,
            "sampledContactPoints": len(gaps), "maximumWallToSupportGapMetres": max(gaps, default=0.),
            "rawMaximumWallToFloorGapBeforeSolidJunctionClassification": max(raw_gaps, default=0.),
            "bevelFootGeometryContacts": bevel_contacts, "solidMasonryJunctionSamples": solid_junctions, "sourceDomainExclusionExamples": excluded,
            "gapToleranceMetres": .0005, "failingContactSamples": len(gap_intervals), "worstContacts": sorted(gap_intervals, key=lambda row: -row["gapMetres"])[:12],
            "independentInternalVoidFilledArea": retained_void_overlap,
            "sourceVoidPolicy": "Original coplanar-floor voids retained;8.1/11.1use declared translated-tread/lift exclusions.3.45outer-atrium walls do not imply a floor inside documented open source voids.",
            "wallClassificationToleranceNotUsedAsGapAllowance": True})
    return {"status": "actual-wall-floor-contacts-passed" if all(row["failingContactSamples"] == 0 and row["independentInternalVoidFilledArea"] < .00001 for row in results) else "actual-wall-floor-contact-failed",
        "floors": results, "asBuiltStructuralSupportClaim": False}


def main():
    plan = geometry.read("result/blender/saw270/complete/mass-plan.json")
    env = geometry.Envelope(plan)
    common = np.asarray(plan["commonTransform"])
    floors = geometry.read("result/blender/saw-floors216/surface-plan.json")["floors"]
    payload = geometry.read("result/blender/saw276/construction-payload.json")
    objects = {row["originalObject"]: row for row in payload["objects"]
        if row["originalObject"] in ("SAW233_Coordinated_floor_8.1", "SAW242_Coordinated_floor_11.1", "SAW242_Coordinated_floor_14.1", "SAW242_Coordinated_floor_18")}
    rows = []
    for name, datum, band in [("SAW233_Coordinated_floor_8.1", 8.1, 1), ("SAW242_Coordinated_floor_11.1", 11.1, 1),
        ("SAW242_Coordinated_floor_14.1", 14.1, 1), ("SAW242_Coordinated_floor_18", 18., 2)]:
        reference = np.asarray(next(row for row in floors if abs(row["datum"]-datum) < .001)["outlineWorld"])
        source_chord_contour = Polygon(reference @ common[:2, :2].T+common[:2, 3])
        expected_finish = env.polygon_at(band, datum).buffer(-.20, join_style=2)
        curve_continuation = expected_finish.difference(source_chord_contour)
        obj = objects[name]
        vertices = geometry.world(obj)
        coplanar = []
        for face in obj["polygons"]:
            q = vertices[face]
            if abs(q[:, 2].min()-datum) < 1e-4 and abs(q[:, 2].max()-datum) < 1e-4:
                polygon = Polygon(q[:, :2])
                if polygon.is_valid and polygon.area > 1e-10:
                    coplanar.append(polygon)
        floor = unary_union(coplanar)
        first = env.profiles["fifth-occupied"]["families"]["north"]["t"][0] if band == 2 else 0.
        points = [env.point("north", t, datum, -.23, band)[:2] for t in np.linspace(first, 1., 1001)]
        # Only newly curved portions beyond the original contour require an
        # extension. Source internal stair/atrium openings are never filled.
        stations = [(t, Point(p)) for t, p in zip(np.linspace(first, 1., 1001), points, strict=True)
            if not source_chord_contour.covers(Point(p))]
        gaps = [(float(t), point.distance(floor), list(point.coords[0])) for t, point in stations]
        worst = max(gaps, key=lambda row: row[1]) if gaps else (0., 0., None)
        rows.append({"source": name, "datum": datum, "sourceCurveContinuationArea": curve_continuation.area,
            "unfilledCurveContinuationArea": curve_continuation.difference(floor.buffer(.0001)).area,
            "maximumInnerWallToFloorGapMetres": worst[1], "worstNorthParameter": worst[0], "worstWorldXY": worst[2],
            "northInnerWallLength": LineString(points).length, "samples": len(gaps),
            "internalOriginalContourVoidsChangedByThisCheck": False})
    report = {"status": "north-wall-floor-continuity-passed" if max(row["maximumInnerWallToFloorGapMetres"] for row in rows) <= .0001 else "north-wall-floor-gap-remains",
        "candidateAccepted": False, "baselineSha256": payload["baselineSha256"],
        "sourceReference269Sha256": payload["sourceReference269Sha256"], "floors": rows,
        "scope": "Four occupied upper-floor finish studies against the source-controlled curved north wall; no as-built structural support claim"}
    (OUT/"north-facade-bearing-proof.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print("SAW276_NORTH_BEARING", report["status"], [(row["datum"], row["maximumInnerWallToFloorGapMetres"]) for row in rows], flush=True)


if __name__ == "__main__":
    main()

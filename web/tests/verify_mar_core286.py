"""Verify the four source-identified MAR wells against the evaluated v284 campus."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from shapely import constrained_delaunay_triangles
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/mar-core286"
CAPTURE = OUT / "evaluated-core.json"
PLAN = ROOT / "result/blender/mar273/plan.json"
PRIOR_THIRD_WALLS = ROOT / "result/blender/mar-core251/plan.json"
SOURCE = ROOT / "data/collections/mar-built-registration-2026/grafton-marshall-built-plans-2022.pdf"
SOURCE_SHA = "d675da320087039168890f7afbf055490f9c8e4530f59921e9e5e53f6fc8bc47"
BASE_SHA = "7645e79fb70b42062e5b0b96cb5afa59ca2e1f2461f704d79856c6f793064ed8"
DECK = "MAR273_third_south_deck_solid_coordinated"
THIRD_WALLS = (
    "MAR273_third_south_lift_core_walls_coordinated",
    "MAR273_third_transverse_lift_core_extension",
)
MODEL_EDGE_TOLERANCE = 0.0001


def sha(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text())


def clip_face(points, normal, distance):
    """Clip the actual triangle or resulting face against one closed half-space."""
    offsets = points @ normal - distance
    vertices = []
    previous, previous_offset = points[-1], offsets[-1]
    for current, offset in zip(points, offsets, strict=True):
        if (previous_offset >= 0) != (offset >= 0):
            fraction = previous_offset / (previous_offset - offset)
            vertices.append(previous + fraction * (current - previous))
        if offset >= 0:
            vertices.append(current)
        previous, previous_offset = current, offset
    return np.asarray(vertices)


def prism_pieces(region, low, high):
    for piece in constrained_delaunay_triangles(region).geoms:
        points = np.asarray(orient(piece).exterior.coords[:-1])
        edges = np.roll(points, -1, axis=0) - points
        planes = []
        for point, edge in zip(points, edges, strict=True):
            normal = np.array([-edge[1], edge[0], 0.])
            planes.append((normal, float(normal[:2] @ point)))
        planes.extend(((np.array([0., 0., 1.]), low), (np.array([0., 0., -1.]), -high)))
        yield piece.bounds, planes


def obstructions(meshes, region, low, high):
    """Sum actual face area inside a clearance prism, including vertical faces."""
    results = {}
    for (minx, miny, maxx, maxy), planes in prism_pieces(region, low, high):
        region_low = np.array([minx, miny, low])
        region_high = np.array([maxx, maxy, high])
        for name, triangles, lower, upper in meshes:
            relevant = np.all(upper >= region_low, axis=1) & np.all(lower <= region_high, axis=1)
            for face in triangles[relevant]:
                for normal, distance in planes:
                    face = clip_face(face, normal, distance)
                    if len(face) < 3:
                        break
                if len(face) < 3:
                    continue
                area = np.linalg.norm(np.cross(face[1:-1] - face[0], face[2:] - face[0]), axis=1).sum() / 2
                if area > 1e-8:
                    row = results.setdefault(name, {"faceFragments": 0, "areaM2": 0., "sampleZ": []})
                    row["areaM2"] += float(area)
                    row["faceFragments"] += 1
                    if len(row["sampleZ"]) < 12:
                        row["sampleZ"].append(float(face[:, 2].mean()))
    return results


def footprint(triangles, z=None):
    if z is not None:
        triangles = triangles[np.max(np.abs(triangles[:, :, 2] - z), axis=1) < 0.000005]
    polygons = [Polygon(face[:, :2]) for face in triangles]
    return unary_union([polygon for polygon in polygons if polygon.is_valid and polygon.area > 1e-10])


def door_polygon(row):
    points = row["world"]
    if isinstance(points[0], dict):
        shape = points[0]
        return Polygon(shape["outer"], shape["holes"])
    return Polygon(points)


def first_hit(triangles, origin, direction, length):
    """Return the nearest actual ray hit, independent of Blender's old proof."""
    edges = triangles[:, 1:] - triangles[:, :1]
    cross = np.cross(direction, edges[:, 1])
    det = np.sum(edges[:, 0] * cross, axis=1)
    usable = np.abs(det) > 1e-12
    if not np.any(usable):
        return None
    start = origin - triangles[usable, 0]
    det = det[usable]
    perpendicular = np.cross(start, edges[usable, 0])
    u = np.sum(start * cross[usable], axis=1) / det
    v = perpendicular @ direction / det
    position = np.sum(edges[usable, 1] * perpendicular, axis=1) / det
    hits = position[(u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8) & (position >= 0) & (position <= length)]
    return float(hits.min()) if len(hits) else None


def seam_evidence(walls, extension, probes, low, head, top):
    results = []
    heights = [low + 0.05, (low + head) / 2, head - 0.05, head + 0.05, (head + top) / 2, top - 0.05]
    for probe in probes:
        direction = np.array([*probe["outwardXY"], 0.])
        for height in heights:
            point = np.array([*probe["pointXY"], height])
            left = first_hit(walls, point - direction * 0.02, direction, 0.04)
            right = first_hit(extension, point + direction * 0.02, -direction, 0.04)
            gap = abs(0.04 - left - right) if left is not None and right is not None else None
            results.append({"positionXY": probe["pointXY"], "zM": height, "seamM": gap})
    return results


def third_wall_source_review(plan, actual):
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(ROOT / "web/tools"))
    from refine_mar273 import source_geometry

    prior = read(PRIOR_THIRD_WALLS)
    assert prior["sourcePdfSha256"] == SOURCE_SHA and prior["sourceFloor"] == "third"
    source_fills = [Polygon(row["outer"], row["holes"]) for row in prior["lowerFootprint"]]
    _, _, _, _, transverse = source_geometry()
    source_fills.append(transverse["lower"])
    source = unary_union(source_fills)
    wells = unary_union([Polygon(row["outer"], row["holes"]) for row in plan["envelopes"]])
    cut = wells.buffer(plan["envelopeNumericalExpansionM"], join_style=2)
    coordinated = source.difference(cut)
    return {
        "thirdPlanWallAreaM2": source.area,
        "trimForSecondAndThirdSourceEnvelopeM2": source.intersection(cut).area,
        "actualWallBaseAreaM2": actual.area,
        "sourceWallAreaMissingBeyond0_2mmM2": coordinated.difference(actual.buffer(0.0002)).area,
        "actualWallAreaOutsideSourceBeyond0_2mmM2": actual.difference(coordinated.buffer(0.0002)).area,
    }


def main():
    capture, plan = read(CAPTURE), read(PLAN)
    assert capture["baselineSha256"] == BASE_SHA
    assert capture["sourceRegistrationSha256"] == sha(PLAN) and sha(SOURCE) == SOURCE_SHA
    assert len(capture["roomMemberships"]) == 35 and len(capture["mar273ObjectsMatched"]) == 7

    triangles = {row["name"]: np.asarray(row["triangles"]) for row in capture["objects"]}
    boxes = [(name, data, data.min(axis=1), data.max(axis=1)) for name, data in triangles.items()]
    extension = plan["thirdExtension"]
    low, head, top = (extension[key] for key in ("low", "doorHead", "top"))
    clear_low, clear_high = 12.4, top - MODEL_EDGE_TOLERANCE
    deck = footprint(triangles[DECK], low)
    ceiling = footprint(triangles[capture["protectedHigherPlate"]["name"]], top)
    deck_polygons = [deck] if deck.geom_type == "Polygon" else list(deck.geoms)
    holes = [Polygon(ring) for polygon in deck_polygons for ring in polygon.interiors]
    shaft_review = []
    for shaft in plan["registration"]["shafts"]:
        envelope = Polygon(shaft["envelope"])
        third = Polygon(shaft["thirdInner"])
        opening = next((hole for hole in holes if hole.covers(third.representative_point())), None)
        intrusions = obstructions(
            boxes, envelope.buffer(-MODEL_EDGE_TOLERANCE, join_style=2), clear_low, clear_high
        )
        shaft_review.append({
            "id": shaft["id"],
            "thirdSourceAreaM2": third.area,
            "actualThirdDeckOpeningAreaM2": opening.area if opening is not None else None,
            "thirdSourceAreaOutsideOpeningM2": third.difference(opening.buffer(MODEL_EDGE_TOLERANCE)).area if opening is not None else third.area,
            "actualHigherPlateCoverageFraction": ceiling.intersection(third).area / third.area,
            "actualFaceIntrusionsByObject": intrusions,
        })

    doors = []
    for row in extension["doors"]:
        region = door_polygon(row)
        clear = region.buffer(-0.004, join_style=2)
        intrusions = obstructions(boxes, clear, low + 0.005, head - 0.005)
        doors.append({"id": row["id"], "testedAreaM2": clear.area, "actualFaceIntrusionsByObject": intrusions})

    bearings, wall_bases = [], []
    for name in THIRD_WALLS:
        feet, heads = footprint(triangles[name], low), footprint(triangles[name], top)
        wall_bases.append(feet)
        bearings.append({
            "object": name,
            "baseContactAreaM2": feet.area,
            "unsupportedBaseAreaM2": feet.difference(deck.buffer(MODEL_EDGE_TOLERANCE)).area,
            "headContactAreaM2": heads.area,
            "unsupportedHeadAreaM2": heads.difference(ceiling.buffer(MODEL_EDGE_TOLERANCE)).area,
        })
    seams = seam_evidence(
        triangles[THIRD_WALLS[0]], triangles[THIRD_WALLS[1]], extension["seamProbes"], low, head, top
    )
    wall_source = third_wall_source_review(plan, unary_union(wall_bases))
    findings = []
    for row in shaft_review:
        if (
            row["actualThirdDeckOpeningAreaM2"] is None
            or row["thirdSourceAreaOutsideOpeningM2"] > 0.00015
            or row["actualFaceIntrusionsByObject"]
        ):
            findings.append(f"Lift shaft {row['id']} has a covered opening or a mesh intrusion")
    for row in doors:
        if row["testedAreaM2"] <= 0 or row["actualFaceIntrusionsByObject"]:
            findings.append(f"Door opening {row['id']} has a mesh intrusion or invalid clearance area")
    for row in bearings:
        if (
            min(row["baseContactAreaM2"], row["headContactAreaM2"]) <= 0
            or max(row["unsupportedBaseAreaM2"], row["unsupportedHeadAreaM2"]) > 0.00015
        ):
            findings.append(f"Wall {row['object']} has a missing slab contact")
    if not seams or any(row["seamM"] is None or row["seamM"] > extension["seamToleranceM"] for row in seams):
        findings.append("The retained and transverse third-floor wall batches do not meet at all sampled heights")
    if max(wall_source[key] for key in (
        "sourceWallAreaMissingBeyond0_2mmM2", "actualWallAreaOutsideSourceBeyond0_2mmM2"
    )) > 0.00015:
        findings.append("Third-floor wall base differs from the independently registered plan fills")

    report = {
        "status": "current-bounded-core-verified" if not findings else "current-bounded-core-findings",
        "findings": findings,
        "baselineSha256": BASE_SHA,
        "nativeReadOnly": True,
        "newComponentCreated": False,
        "actualCaptureSha256": sha(CAPTURE),
        "captureScriptSha256": sha(Path(__file__).with_name("inspect_mar_core286.py")),
        "verificationScriptSha256": sha(Path(__file__)),
        "thirdFloorIndependentSource": {"pdf": str(SOURCE.relative_to(ROOT)), "sha256": SOURCE_SHA, "page": 1},
        "boundedAirTestHeightM": [clear_low, clear_high],
        "shaftModelEdgeToleranceM": MODEL_EDGE_TOLERANCE,
        "doorJambInsetM": 0.004,
        "shaftReview": shaft_review,
        "thirdFloorDoorReview": doors,
        "thirdFloorWallBearingReview": bearings,
        "thirdFloorWallSourceReview": wall_source,
        "thirdCoreVerticalJointSamples": seams,
        "thirdCoreJointToleranceM": extension["seamToleranceM"],
        "protectedHigherPlate": capture["protectedHigherPlate"],
        "roomMembershipsObserved": len(capture["roomMemberships"]),
        "sourceBoundary": "Level 02 and Level 03 have separate plan controls. The higher plate needs independently registered Level 04 or above shaft boundaries and vertical datums.",
        "nextSource": {
            "request": "Dated MAR Level 04 record architectural and structural plans showing the four main-core shaft outlines and level datums",
            "responsibleTeam": "LSE Estates Property and Space Management",
            "contactPage": "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/property-and-space-management",
            "buildingGuide": "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/development-projects/the-marshall-building/building-user-guide",
            "guideRetrieval": "Linked PDF redirects to LSE sign-in. Contents have not been verified.",
        },
    }
    (OUT / "actual-geometry-review.json").write_text(json.dumps(report, indent=2) + "\n")
    print("MAR_CORE286_ACTUAL_REVIEW", report["status"], "shafts", len(shaft_review), "doorways", len(doors), "joint samples", len(seams))
    assert not findings, findings


if __name__ == "__main__":
    main()

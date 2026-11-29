"""Partition duplicate Portsmouth paving tops from a fingerprint-matched capture."""

import hashlib
import json
import struct
from pathlib import Path

from shapely import (
    Point,
    Polygon,
    STRtree,
    constrained_delaunay_triangles,
    get_parts,
    intersection,
    prepare,
    union_all,
)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/portsmouth285"
CAPTURE = ROOT / "result/blender/street-ground234/native-surfaces.json"
PROTECTED = ROOT / "result/blender/stage283/baseline-state.json"
ACCEPTED = ROOT / "result/blender/stage283/building-refinement.json"
PLAN = OUTPUT / "plan.json"
REFERENCE = ROOT / "data/collections/public-realm-2026/sources.json"
BASELINE_SHA256 = "e94de986506fbb9a577314ae8d871e45c1d412a66b39d7a11c3c52e8c232d99a"
SOURCE = "SITE194_SITE_V47_Portsmouth_Street"
REPLACEMENT = "SITE285_Portsmouth_paving_partitioned_edges"
TOP_Z = 0.05
CONTACT_WIDTH_M = 0.00035
MIN_AREA_M2 = 1e-8
REVIEW_POINT = (-14.876, 27.338)
REVIEW_RADIUS_M = 5.0


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def top_face(row):
    return all(abs(point[2] - TOP_Z) < 1e-6 for point in row["points"])


def polygon(row):
    return Polygon([point[:2] for point in row["points"]])


def stored_coordinates(piece):
    # Use the same float32 coordinates as Blender to reject collapsed triangles.
    return [
        [struct.unpack("f", struct.pack("f", v))[0] for v in point]
        for point in list(piece.exterior.coords)[:-1]
    ]


def triangulate(geometry):
    triangles = []
    for piece in get_parts(geometry):
        if piece.geom_type != "Polygon" or piece.area < MIN_AREA_M2:
            continue
        for triangle in constrained_delaunay_triangles(piece).geoms:
            points = stored_coordinates(triangle)
            if Polygon(points).area > MIN_AREA_M2:
                triangles.append(points)
    return triangles


def main():
    capture = json.loads(CAPTURE.read_text())
    protected = json.loads(PROTECTED.read_text())
    accepted = json.loads(ACCEPTED.read_text())
    assert accepted["sourceModelSha256"] == BASELINE_SHA256
    assert (
        SOURCE not in accepted["archivedObjects"]
        and not protected["visibility"][SOURCE]
    )
    batch = next(row for row in capture["objects"] if row["name"] == SOURCE)
    assert batch["fingerprint"] == protected["fingerprints"][SOURCE]
    tops = [row for row in batch["faces"] if top_face(row)]
    first = [(row, polygon(row)) for row in tops if "edge_1" in (row["material"] or "")]
    second = [
        (row, polygon(row)) for row in tops if "edge_2" in (row["material"] or "")
    ]
    assert first and second
    assert all(len(row["points"]) == 3 for row, _ in first + second)
    assert all(part.is_valid for _, part in first + second)
    keep = union_all([part for _, part in first])
    # Offset the union, rather than each triangle. The retained strip follows
    # only the outer boundary, including the boundary of any genuine holes.
    cut = keep.buffer(-CONTACT_WIDTH_M, join_style="mitre")
    cut_index = STRtree(get_parts(cut))
    review = Point(REVIEW_POINT).buffer(REVIEW_RADIUS_M)
    prepare(review)

    repairs, old_pieces, new_pieces = [], [], []
    support_probes = []
    for row, part in second:
        if part.area < MIN_AREA_M2 or not review.intersects(part):
            continue
        nearby = cut_index.query(part, predicate="intersects")
        if not len(nearby):
            continue
        local_cut = union_all(cut_index.geometries[nearby])
        removed = intersection(part, local_cut)
        if removed.area < MIN_AREA_M2:
            continue
        remainder = part.difference(local_cut)
        triangles = triangulate(remainder)
        stored = union_all([Polygon(points) for points in triangles])
        assert stored.difference(part.buffer(0.00002)).area < MIN_AREA_M2
        assert part.difference(stored.union(removed).buffer(0.00002)).area < MIN_AREA_M2
        witness = removed.representative_point()
        support_probes.append([witness.x, witness.y])
        repairs.append(
            {
                "sourceFace": row["index"],
                "sourceCorners": row["points"],
                "material": row["material"],
                "trianglesXY": triangles,
            }
        )
        old_pieces.append(part)
        new_pieces.extend(Polygon(coords) for coords in triangles)

    old_edited = union_all(old_pieces)
    prepare(old_edited)
    new_edited = union_all(new_pieces)
    original_overlap = keep.intersection(old_edited)
    remaining_overlap = keep.intersection(new_edited)
    candidate_coverage = keep.union(new_edited)
    coverage_loss = old_edited.difference(candidate_coverage)
    reduction = original_overlap.area - remaining_overlap.area
    new_count = len(new_pieces)
    assert reduction > 0.08 and remaining_overlap.area < original_overlap.area * 0.12
    assert new_count - len(repairs) <= 300
    assert coverage_loss.area < 0.001
    assert (
        coverage_loss.difference(candidate_coverage.buffer(0.00002)).area < MIN_AREA_M2
    )

    upper = []
    for context in capture["objects"]:
        name = context["name"]
        if context["fingerprint"] != protected["fingerprints"].get(name):
            continue
        if protected["visibility"][name] or name in accepted["archivedObjects"]:
            continue
        for row in context["faces"]:
            if row["z"] <= TOP_Z + 0.0001:
                continue
            part = polygon(row)
            if (
                part.is_valid
                and part.area >= MIN_AREA_M2
                and old_edited.intersects(part)
            ):
                upper.append(part)
    exposed = old_edited.difference(new_edited).difference(union_all(upper))
    largest_exposed = max(get_parts(exposed), key=lambda piece: piece.area)
    assert largest_exposed.area > 0.02
    preview_point = list(largest_exposed.representative_point().coords[0])
    plan = {
        "baselineSha256": BASELINE_SHA256,
        "sourceObject": SOURCE,
        "replacementObject": REPLACEMENT,
        "targetCollection": "00_SITE",
        "sourceFingerprint": batch["fingerprint"],
        "nativeCaptureSHA256": capture["baselineSha256"],
        "sourceMaterials": batch["materials"],
        "sourceHashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (CAPTURE, PROTECTED, ACCEPTED, REFERENCE)
        },
        "sourceSummary": {
            "publicScheme": "Westminster City Council lists completed shared Yorkstone setts in Portsmouth Street.",
            "publicSchemeUrl": "https://www.westminstertransportationservices.co.uk/projects/project_details.php?id=541",
            "lseContextUrl": "https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/development-projects",
            "ownershipBasis": "The two edge materials already belong to one Portsmouth paving object. The production v283 GLB establishes the location of the largest edge overlap. The review uses that point to select whole edge_2 triangles within one local join, then clips them against edge_1.",
            "limits": "The municipal scheme establishes the finished surface type. The native faces establish repair coordinates. Original inferred paver sizes, materials and level remain in use.",
        },
        "editWindow": {"centreXY": REVIEW_POINT, "selectionRadiusM": REVIEW_RADIUS_M},
        "measurements": {
            "surfaceZM": TOP_Z,
            "contactWidthM": CONTACT_WIDTH_M,
            "positiveOverlapBeforeM2": original_overlap.area,
            "positiveOverlapAfterM2": remaining_overlap.area,
            "overlapReductionM2": reduction,
            "surfaceUnionLossFromFloat32M2": coverage_loss.area,
            "removedAreaWithoutHigherSiteCapM2": exposed.area,
            "facesReplaced": len(repairs),
            "replacementFaces": new_count,
        },
        "previewPoint": preview_point,
        "proofProbeXY": support_probes,
        "repairs": repairs,
    }
    PLAN.write_text(json.dumps(plan, indent=2) + "\n")
    print(
        "PORTSMOUTH285_PLAN", plan["measurements"], "camera", preview_point, flush=True
    )


if __name__ == "__main__":
    main()

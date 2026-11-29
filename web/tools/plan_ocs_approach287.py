"""Plan stone seats and a bounded paving return from the archived native contacts."""

import hashlib
import json
from pathlib import Path

import numpy as np
from shapely import (
    LineString,
    Polygon,
    constrained_delaunay_triangles,
    get_parts,
    union_all,
)
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/ocs-approach287"
CAPTURE = OUTPUT / "native-surfaces.json"
PHOTO = (
    ROOT / "data/collections/exterior_photos_round4/images/OCS/OCS_sykes_complete_1.png"
)
BASELINE_SHA256 = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
PAVING = "SITE285_Portsmouth_paving_partitioned_edges"
DATUM = "SITE216_Expanded_flat_map_datum"
STONE_EDGE_MATERIAL = "SITE_V47_edge_1.001"
CONTACT_M = 0.001
SEAT_REVEAL_M = 0.0015
PAVING_CLEARANCE_M = 0.00035
REVIEW_REACH_M = 0.16


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def threshold_solids(source):
    vertices = np.array(source["verticesWorld"])
    assert vertices.shape == (16, 3) and len(source["faces"]) == 12
    parts = []
    for start in (0, 8):
        prism = vertices[start : start + 8]
        faces = [
            face
            for face in source["faces"]
            if all(start <= i < start + 8 for i in face)
        ]
        assert len(faces) == 6
        lower, upper = prism[:, 2].min(), prism[:, 2].max()
        floor = prism[np.abs(prism[:, 2] - lower) < 1e-6, :2]
        profile = orient(Polygon(floor).convex_hull)
        a, b = prism[[0, 4], :2]
        axis = (b - a) / np.linalg.norm(b - a)
        outward = np.array((axis[1], -axis[0]))
        assert all(np.dot(p - a, outward) < 0.000001 for p in floor)
        assert all(
            abs(p - expected) < 0.000002
            for p, expected in zip((lower, upper), (0.138, 0.218))
        )
        parts.append((profile, a, b, outward, float(lower), float(upper)))
    return parts


def planar_xy(row, z_limits):
    rings = []
    for triangle in row["triangles"]:
        points = np.array(triangle["corners"])
        bottom, top = points[:, 2].min(), points[:, 2].max()
        if top - bottom > 0.00001 or not z_limits[0] <= bottom <= z_limits[1]:
            continue
        polygon = Polygon(points[:, :2])
        if polygon.is_valid and polygon.area > 1e-8:
            rings.append(polygon)
    return union_all(rings)


def body(shape, bottom, top, material, use):
    assert shape.geom_type == "Polygon" and shape.is_valid and not shape.interiors
    outline = orient(shape)
    triangles = [
        list(orient(triangle).exterior.coords)[:-1]
        for triangle in constrained_delaunay_triangles(outline).geoms
    ]
    assert abs(sum(Polygon(coords).area for coords in triangles) - outline.area) < 1e-7
    return {
        "use": use,
        "material": material,
        "bottomZ": bottom,
        "topZ": top,
        "outlineXY": list(outline.exterior.coords)[:-1],
        "capTrianglesXY": triangles,
        "footprintAreaM2": outline.area,
    }


def main():
    capture = json.loads(CAPTURE.read_text())
    assert capture["baselineSha256"] == BASELINE_SHA256
    source = capture["source"]
    batches = {row["object"]: row for row in capture["batches"]}
    assert source["fingerprint"] == batches[source["object"]]["fingerprint"]
    paving = planar_xy(batches[PAVING], (0.039, 0.051))
    datum = planar_xy(batches[DATUM], (-0.051, -0.049))
    street_z, datum_z = 0.05, -0.05
    bottom_z = datum_z - CONTACT_M
    parts, routes = [], []
    missing_area = 0.0
    for index, (profile, a, b, outward, lower, upper) in enumerate(
        threshold_solids(source)
    ):
        door = "west" if index == 0 else "east"
        seat = profile.buffer(-SEAT_REVEAL_M, join_style="mitre")
        assert datum.covers(seat)
        parts.append(
            body(
                seat,
                bottom_z,
                lower + CONTACT_M,
                source["material"],
                f"{door}-threshold-seat",
            )
        )
        toe = LineString((a, b))
        strip = Polygon(
            (a, b, b + REVIEW_REACH_M * outward, a + REVIEW_REACH_M * outward)
        )
        far_edge = LineString(
            (a + REVIEW_REACH_M * outward, b + REVIEW_REACH_M * outward)
        )
        missing = strip.difference(paving)
        assert missing.distance(toe) < 0.001 or missing.is_empty
        assert missing.intersection(far_edge).length < 0.00001
        missing_area += missing.area
        if missing.area > 0.001:
            # The sub-millimetre overlap keeps the independent Draco batches
            # in contact. The remainder fills the observed gap only.
            seat_contact = 2 * SEAT_REVEAL_M
            contact_strip = Polygon(
                (
                    a - seat_contact * outward,
                    b - seat_contact * outward,
                    b + REVIEW_REACH_M * outward,
                    a + REVIEW_REACH_M * outward,
                )
            )
            repair = contact_strip.difference(
                paving.buffer(-PAVING_CLEARANCE_M)
            ).intersection(missing.buffer(seat_contact + CONTACT_M))
            repair = repair.simplify(0.00002, preserve_topology=True)
            covers = [part for part in get_parts(repair) if part.area > 0.000001]
            assert len(covers) == 1 and datum.covers(covers[0])
            apron = covers[0]
            assert missing.difference(apron.buffer(0.00002)).area < 1e-7
            assert apron.intersection(paving).area < 0.0007
            parts.append(
                body(
                    apron,
                    bottom_z,
                    street_z,
                    STONE_EDGE_MATERIAL,
                    f"{door}-paving-return",
                )
            )
        else:
            apron = Polygon()
        centres = [list(a + (b - a) * frac) for frac in np.linspace(0.1, 0.9, 9)]
        routes.append(
            {
                "door": door,
                "outwardXY": outward.tolist(),
                "toeProbeXY": centres,
                "oldThresholdUndersideZ": lower,
                "oldThresholdTopZ": upper,
                "existingPavingAtFootprintM2": paving.intersection(profile).area,
                "pavingDeficitM2": missing.area,
                "pavingReturnM2": apron.area,
            }
        )

    assert len(parts) == 3 and 0.025 < missing_area < 0.04
    triangle_count = sum(
        2 * (len(part["outlineXY"]) + len(part["capTrianglesXY"])) for part in parts
    )
    assert triangle_count <= 60
    plan = {
        "baselineSha256": BASELINE_SHA256,
        "sourceThreshold": source["object"],
        "sourceFingerprints": {
            name: batches[name]["fingerprint"]
            for name in (source["object"], PAVING, DATUM)
        },
        "sourceHashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in (CAPTURE, PHOTO)
        },
        "addedObject": "SITE287_OCS_threshold_seats_and_paving_return",
        "targetCollection": "00_SITE",
        "materials": [source["material"], STONE_EDGE_MATERIAL],
        "sourceEvidence": {
            "completedShopPhoto": str(PHOTO.relative_to(ROOT)),
            "contractor": "Sykes & Son",
            "engineerProject": "https://www.ayesa.com/en/projects/the-old-curiosity-shop/",
            "municipalStreetProject": "https://www.westminstertransportationservices.co.uk/projects/project_details.php?id=541",
            "observation": "The completed storefront photograph shows both existing thresholds seated at continuous paving. The engineering project notes the pavement was regraded and Westminster identifies completed Yorkstone setts.",
            "limits": "All levels are inherited from saved v286 faces. The photo establishes a physically seated threshold and continuous paving, with no surveyed riser, slope or access classification.",
        },
        "stoneSurfaceZ": street_z,
        "nativeDatumZ": datum_z,
        "thresholdSeatRevealM": SEAT_REVEAL_M,
        "pavingDeficitFilledM2": missing_area,
        "triangles": triangle_count,
        "routeWitnesses": routes,
        "closedBodies": parts,
    }
    (OUTPUT / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print("OCS_APPROACH287_PLAN", len(parts), triangle_count, missing_area, flush=True)


if __name__ == "__main__":
    main()

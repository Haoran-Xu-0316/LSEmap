"""Register the five photographed Sardinia Street stripes to the native asphalt."""

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from shapely import LineString, Point, Polygon, get_parts, union_all
from shapely.geometry.polygon import orient

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/sardinia-crossing288"
CAPTURE = OUTPUT / "native-surfaces.json"
MAP = ROOT / "result/blender/site_geometry.json"
OSM = ROOT / "data/collections/streets/raw/osm_map.osm"
PHOTO_DOCUMENT = ROOT / "data/collections/streets/raw/public_realm_strategy_2022.pdf"
BASELINE_SHA256 = "6b5f14c2fa19db53e1a911e5919fcb4b3dfb7312b81859b84f11d4e39739a412"
ASPHALT = "STREET227_Asphalt_clipped_beneath_retained_stone"
CROSSING_ASPHALT = "STREET234_Mapped_asphalt_footways_deduplicated_with_contact_guard"
CROSSING = "way/1337628689"
ROAD = "way/148386205"
SURFACE_Z = 0.024
HALF_LENGTH_M = 1.20
OUTER_MARGIN_M = 0.18
STRIPE_COUNT = 5
PAINT_FRACTION = 0.56


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def ground_polygons(batch, min_z, max_z):
    polygons = []
    for triangle in batch["triangles"]:
        points = triangle["corners"]
        z = [p[2] for p in points]
        if max(z) - min(z) < 0.00001 and min_z <= min(z) <= max_z:
            polygon = Polygon([p[:2] for p in points])
            if polygon.is_valid and polygon.area > 1e-8:
                polygons.append(polygon)
    return union_all(polygons)


def road_cross_section(pavement, origin, across):
    line = LineString((origin - 12 * across, origin + 12 * across))
    sections = [
        part
        for part in get_parts(pavement.intersection(line))
        if part.geom_type == "LineString" and part.distance(Point(origin)) < 0.00001
    ]
    assert len(sections) == 1
    offsets = [np.dot(np.array(xy) - origin, across) for xy in sections[0].coords]
    return min(offsets), max(offsets)


def main():
    capture = json.loads(CAPTURE.read_text())
    assert capture["baselineSha256"] == BASELINE_SHA256
    batches = {row["name"]: row for row in capture["batches"]}
    pavement = ground_polygons(
        batches[ASPHALT], SURFACE_Z - 0.000001, SURFACE_Z + 0.000001
    )
    crossing_surface = ground_polygons(
        batches[CROSSING_ASPHALT], SURFACE_Z - 0.000001, SURFACE_Z + 0.000001
    )
    asphalt_support = pavement.union(crossing_surface).buffer(-0.00002)
    map_site = json.loads(MAP.read_text())
    crossing = next(row for row in map_site["roads"] if row["id"] == CROSSING)
    road = next(row for row in map_site["roads"] if row["id"] == ROAD)
    source_way = ET.parse(OSM).find(f"way[@id='{CROSSING.split('/')[1]}']")
    properties = {tag.attrib["k"]: tag.attrib["v"] for tag in source_way.findall("tag")}
    assert (
        properties["crossing:markings"] == "zebra"
        and properties["footway"] == "crossing"
    )
    coordinates = np.array(crossing["geometry"]["coordinates"])
    assert len(coordinates) == 3 and crossing["properties"]["surface"] == "asphalt"
    assert any(
        np.linalg.norm(np.array(p) - coordinates[1]) < 0.00002
        for p in road["geometry"]["coordinates"]
    )
    across = coordinates[-1] - coordinates[0]
    across /= np.linalg.norm(across)
    along = np.array((-across[1], across[0]))
    centre = coordinates[1]
    bounds = [
        road_cross_section(pavement, centre + along * u, across)
        for u in np.linspace(-HALF_LENGTH_M, HALF_LENGTH_M, 9)
    ]
    edge_left = max(pair[0] for pair in bounds)
    edge_right = min(pair[1] for pair in bounds)
    lo, hi = edge_left + OUTER_MARGIN_M, edge_right - OUTER_MARGIN_M
    assert 3.0 < hi - lo < 12.0
    pitch = (hi - lo) / STRIPE_COUNT

    stripes = []
    for index in range(STRIPE_COUNT):
        offset = lo + (index + 0.5) * pitch
        stripe_centre = centre + across * offset
        width = pitch * PAINT_FRACTION
        rectangle = orient(
            Polygon(
                [
                    stripe_centre + across * a + along * b
                    for a, b in (
                        (-width / 2, -HALF_LENGTH_M),
                        (width / 2, -HALF_LENGTH_M),
                        (width / 2, HALF_LENGTH_M),
                        (-width / 2, HALF_LENGTH_M),
                    )
                ]
            )
        )
        assert asphalt_support.covers(rectangle)
        stripes.append(
            {
                "index": index + 1,
                "outlineXY": list(rectangle.exterior.coords)[:-1],
                "areaM2": rectangle.area,
                "centreXY": stripe_centre.tolist(),
            }
        )
    marking_area = union_all([Polygon(row["outlineXY"]) for row in stripes])
    for row in capture["batches"]:
        surface_above_road = ground_polygons(row, SURFACE_Z + 0.0002, SURFACE_Z + 0.11)
        assert marking_area.intersection(surface_above_road).area < 0.00001, row["name"]

    waypoint = LineString(coordinates)
    plan = {
        "baselineSha256": BASELINE_SHA256,
        "addedObject": "SITE288_Sardinia_street_five_zebra_stripes",
        "targetCollection": "00_SITE",
        "material": "COURTS212_white_tennis_paint",
        "sourceRoad": ASPHALT,
        "supportObjects": [ASPHALT, CROSSING_ASPHALT],
        "sourceFingerprints": {
            name: batches[name]["fingerprint"] for name in (ASPHALT, CROSSING_ASPHALT)
        },
        "sourceHashes": {
            str(path.relative_to(ROOT)): sha256(path)
            for path in (CAPTURE, MAP, OSM, PHOTO_DOCUMENT)
        },
        "sourceEvidence": {
            "localOfficialAudit": str(PHOTO_DOCUMENT.relative_to(ROOT)),
            "auditUrl": "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/2022-LSE-Public-Realm-Strategy.pdf",
            "pdfPageOneBased": 58,
            "printedPages": [114, 115],
            "photoPublicationYear": 2022,
            "photoCaptureDate": None,
            "identifiedPhotograph": "Bottom right existing-condition photograph, looking along Sardinia Street with Sardinia House left and CKK right. Five white stripes are visible on the asphalt.",
            "accessGuideUrl": "https://www.accessable.co.uk/london-school-of-economics/access-guides/route-plan-7-the-cheng-kin-ku-building-to-sir-arthur-lewis-building",
            "osmWay": CROSSING,
            "osmTimestamp": source_way.attrib["timestamp"],
            "osmTags": properties,
            "limits": "The photograph supports the identifiable crossing and five painted bands. The archived marked centreline and saved asphalt determine placement. Band length and proportional spacing are visual model estimates, not a measured current crossing plan.",
        },
        "centreXY": centre.tolist(),
        "roadAxisXY": along.tolist(),
        "crossingAxisXY": across.tolist(),
        "sourceCrossingCoordinates": coordinates.tolist(),
        "actualRoadSupportWidthM": edge_right - edge_left,
        "estimatedPaintLengthM": 2 * HALF_LENGTH_M,
        "roadSurfaceZ": SURFACE_Z,
        "paintBottomZ": SURFACE_Z - 0.0002,
        "paintTopZ": SURFACE_Z + 0.0018,
        "paintAreaM2": marking_area.area,
        "stripes": stripes,
        "crossingCentrelineProbes": [
            list(waypoint.interpolate(t, normalized=True).coords[0])
            for t in np.linspace(0.03, 0.97, 33)
        ],
    }
    (OUTPUT / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(
        "SARDINIA288_PLAN",
        STRIPE_COUNT,
        marking_area.area,
        edge_right - edge_left,
        flush=True,
    )


if __name__ == "__main__":
    main()

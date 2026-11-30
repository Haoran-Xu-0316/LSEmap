"""Pack a local OpenStreetMap extract into the browser's distant London layer."""

import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

from shapely import set_precision
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import polygonize, unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/collections/london-district/central-london.osm.gz"
CONTEXT_MASK = ROOT / "data/collections/london-district/campus-context-mask.json"
OUTPUT = ROOT / "web/public/environment/london-district.json"
CORE = box(-193, -195, 184, 251)
CORE_ROADS = box(-345, -355, 324, 393)
REGION = box(-760, -610, 710, 800)
ORIGIN = -0.1167, 51.5146
ROAD_WIDTHS = {"trunk": 17, "primary": 12, "secondary": 9, "tertiary": 7,
               "residential": 5.5, "unclassified": 5.5, "living_street": 4.5}


def ecef(lon, lat):
    lon, lat = math.radians(lon), math.radians(lat)
    e2 = 6.69437999014e-3
    radius = 6378137 / math.sqrt(1 - e2 * math.sin(lat) ** 2)
    return (radius * math.cos(lat) * math.cos(lon),
            radius * math.cos(lat) * math.sin(lon),
            radius * (1 - e2) * math.sin(lat))


LON0, LAT0 = map(math.radians, ORIGIN)
ECEF_ORIGIN = ecef(*ORIGIN)


def project(lon, lat):
    dx, dy, dz = (a - b for a, b in zip(ecef(lon, lat), ECEF_ORIGIN))
    return (-math.sin(LON0) * dx + math.cos(LON0) * dy,
            -math.sin(LAT0) * (math.cos(LON0) * dx + math.sin(LON0) * dy)
            + math.cos(LAT0) * dz)


def tags(element):
    return {tag.attrib["k"]: tag.attrib["v"] for tag in element.findall("tag")}


def building_height(properties, area):
    for key, factor, basis in (("height", 1, 2), ("building:levels", 3.25, 1)):
        try:
            height = float(properties.get(key, "").removesuffix(" m")) * factor
            if 3 <= height <= 130:
                return round(height * 4), basis
        except ValueError:
            continue
    return round(min(22, 10 + 0.45 * math.sqrt(area)) * 4), 0


def polygons(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "Polygon":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from polygons(part)


def packed_rings(polygon):
    rings = []
    for linear_ring in [polygon.exterior, *polygon.interiors]:
        points = []
        for east, north in list(linear_ring.coords)[:-1]:
            point = (round(east * 2), round(-north * 2))
            if not points or point != points[-1]:
                points.append(point)
        if len(points) > 1 and points[0] == points[-1]:
            points.pop()
        if len(set(points)) >= 3:
            rings.append([coordinate for point in points for coordinate in point])
        elif not rings:
            return []
    return rings


def read_district():
    with gzip.open(SOURCE, "rb") as stream:
        osm = ET.parse(stream).getroot()
    with SOURCE.open("rb") as stream:
        source_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
    bounds = osm.find("bounds").attrib
    nodes = {node.attrib["id"]: project(float(node.attrib["lon"]), float(node.attrib["lat"]))
             for node in osm.findall("node")}
    ways = {}
    for way in osm.findall("way"):
        ids = [node.attrib["ref"] for node in way.findall("nd")]
        if len(ids) >= 2 and all(node in nodes for node in ids):
            ways[way.attrib["id"]] = [nodes[node] for node in ids], tags(way)

    buildings, relation_members = [], set()
    for relation in osm.findall("relation"):
        properties = tags(relation)
        if properties.get("type") != "multipolygon" or properties.get("building", "no") == "no":
            continue
        parts = {"outer": [], "inner": []}
        member_ids = set()
        for member in relation.findall("member"):
            role, key = member.attrib["role"] or "outer", member.attrib["ref"]
            if role in parts and member.attrib["type"] == "way" and key in ways:
                parts[role].append(LineString(ways[key][0]))
                member_ids.add(key)
        outside = unary_union(list(polygonize(parts["outer"])))
        if outside.is_empty:
            continue
        inside = unary_union(list(polygonize(parts["inner"])))
        buildings.append(("r" + relation.attrib["id"], outside.difference(inside), properties))
        relation_members.update(member_ids)

    roads = []
    for key, (vertices, properties) in ways.items():
        if properties.get("building", "no") != "no" and key not in relation_members:
            if len(vertices) >= 4 and vertices[0] == vertices[-1]:
                buildings.append(("w" + key, Polygon(vertices).buffer(0), properties))
        road = properties.get("highway")
        if road in ROAD_WIDTHS and properties.get("tunnel", "no") == "no":
            roads.append(LineString(vertices).simplify(.6).buffer(ROAD_WIDTHS[road] / 2, quad_segs=1))

    context = shape(json.loads(CONTEXT_MASK.read_text())["geometry"])
    occupied = unary_union([context, CORE])
    candidates = []
    for identifier, geometry, properties in buildings:
        if not REGION.covers(geometry) or geometry.intersects(occupied):
            continue
        candidates.extend((identifier, polygon, properties)
                          for polygon in polygons(geometry.simplify(.9)) if polygon.area >= 30)

    rows, supports = [], []
    tree = STRtree([polygon for _, polygon, _ in candidates])
    retained = set()
    for index, (identifier, polygon, properties) in enumerate(candidates):
        # Discard duplicate ways while retaining real subdivisions and courtyards.
        if any(polygon.intersection(candidates[prior][1]).area > .92 * max(polygon.area, candidates[prior][1].area)
               for prior in tree.query(polygon) if prior in retained):
            continue
        rings = packed_rings(polygon)
        if rings:
            height, basis = building_height(properties, polygon.area)
            rows.append([identifier, height, basis, rings])
            supports.append(polygon)
            retained.add(index)

    road_ground = unary_union(roads).intersection(REGION).difference(CORE_ROADS)
    road_ground = road_ground.difference(unary_union(supports)).simplify(1.2)
    road_regions = []
    for east in range(-768, 768, 256):
        for north in range(-768, 1024, 256):
            cell = road_ground.intersection(box(east, north, east + 256, north + 256))
            for polygon in polygons(set_precision(cell, .5)):
                rings = packed_rings(polygon)
                if rings and polygon.area >= 14:
                    road_regions.append(rings)

    return {
        "source": {
            "attribution": "© OpenStreetMap contributors",
            "license": "https://opendatacommons.org/licenses/odbl/1-0/",
            "url": "https://api.openstreetmap.org/api/0.6/map?bbox=" + ",".join(
                bounds[key] for key in ("minlon", "minlat", "maxlon", "maxlat")),
            "archiveSha256": source_sha256,
        },
        "originLonLat": ORIGIN,
        "bounds": [REGION.bounds[0], -REGION.bounds[3], REGION.bounds[2], -REGION.bounds[1]],
        "buildings": rows,
        "roads": road_regions,
    }


if __name__ == "__main__":
    district = read_district()
    OUTPUT.write_text(json.dumps(district, ensure_ascii=False, separators=(",", ":")) + "\n")
    print(f'{len(district["buildings"])} buildings, {len(district["roads"])} road shapes, {OUTPUT.stat().st_size} bytes')

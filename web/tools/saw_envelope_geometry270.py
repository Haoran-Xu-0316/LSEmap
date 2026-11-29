"""Geometry helpers private to the complete SAW270 source-envelope candidate."""
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, MultiPoint, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
FAMILIES = ("rear", "north", "central", "notch", "return", "south")
BAND_NAMES = (("ground-retained", "first-atrium-enclosure", "low-roof-enclosure"),
    ("second-active-walls", "second", "third", "fourth", "fifth-outer-and-T01"),
    ("fifth-occupied", "sixth-full-slab"), ("sixth-occupied",))
BAND_RANGES = ((0., 7.8), (7.8, 18.), (18., 21.9), (21.9, 28.))


def read(path):
    return json.loads((ROOT/path).read_text())


def world(obj, matrix=None):
    matrix = np.asarray(matrix if matrix is not None else obj["worldMatrix"])
    return np.asarray(obj["vertices"]) @ matrix[:3, :3].T+matrix[:3, 3]


def polygons(geometry):
    if geometry.is_empty:
        return []
    if geometry.geom_type == "Polygon":
        return [geometry]
    return [part for part in getattr(geometry, "geoms", []) if part.geom_type == "Polygon" and part.area > 1e-10]


class Envelope:
    """Piecewise source profiles with a single shared miter at each corner."""

    def __init__(self, plan):
        self.plan = plan
        self.profiles = {row["name"]: row for row in plan["profiles"]}
        self.bands = [[self.profiles[name] for name in names] for names in BAND_NAMES]
        self.lengths = {family: self.profiles["ground-retained"]["families"][family]["length"] for family in FAMILIES}
        self.lengths["return"] = 1.
        self.gradient = np.asarray(plan["mainRoofPlane"]["gradient"])
        self.roof_offset = plan["mainRoofPlane"]["offset"]
        self.bearing_cache = {}
        self.folded_roof = None
        if "mainRoofFold" in plan:
            from saw_folded_roof284 import FoldedRoof
            self.folded_roof = FoldedRoof(plan["mainRoofFold"])

    def rows(self, band, z):
        rows = self.bands[band]
        if len(rows) == 1:
            return rows[0], rows[0], 0.
        for a, b in pairwise(rows):
            if z <= b["datum"]+1e-8:
                return a, b, float(np.clip((z-a["datum"])/(b["datum"]-a["datum"]), 0, 1))
        return rows[-1], rows[-1], 0.

    @staticmethod
    def on_row(row, family, t, offset):
        data = row["families"][family]
        nodes = np.asarray(data["t"])
        points, normals = np.asarray(data["xy"]), np.asarray(data["normals"])
        position = np.array([np.interp(t, nodes, points[:, axis]) for axis in range(2)])
        normal = np.array([np.interp(t, nodes, normals[:, axis]) for axis in range(2)])
        if t < nodes[0] or t > nodes[-1]:
            i, j = (0, 1) if t < nodes[0] else (-2, -1)
            if nodes[j]-nodes[i] > 1e-9:
                position = points[i]+(points[j]-points[i])*(t-nodes[i])/(nodes[j]-nodes[i])
        return position+normal*offset

    def point(self, family, t, z, offset, band):
        a, b, fraction = self.rows(band, z)
        minimum = a["families"][family]["t"][0]*(1-fraction)+b["families"][family]["t"][0]*fraction
        if family == "north" and band == 2 and t < minimum:
            base = self.profiles["fifth-outer-and-T01"]
            left = self.on_row(base, family, 0., offset)
            right = self.on_row(a, family, a["families"][family]["t"][0], offset)*(1-fraction)+self.on_row(b, family, b["families"][family]["t"][0], offset)*fraction
            xy = left+(right-left)*t/minimum
        elif family == "north" and band == 3 and t < minimum:
            full = self.profiles["sixth-full-slab"]
            start = full["families"][family]["t"][0]
            left = self.on_row(full, family, start, offset)
            right = self.on_row(a, family, minimum, offset)
            xy = left+(right-left)*(t-start)/(minimum-start)
        else:
            xy = self.on_row(a, family, t, offset)*(1-fraction)+self.on_row(b, family, t, offset)*fraction
        return np.r_[xy, z]

    def accessory_point(self, family, t, z, offset, band):
        base = self.point(family, t, z, 0., band)
        a = self.point(family, t-1e-5, z, 0., band)[:2]
        b = self.point(family, t+1e-5, z, 0., band)[:2]
        tangent = b-a
        if np.linalg.norm(tangent) > 1e-9:
            tangent /= np.linalg.norm(tangent)
            base[:2] += np.array([-tangent[1], tangent[0]])*offset
        return base

    def roof_top(self, xy):
        if self.folded_roof is not None:
            return self.folded_roof.height(*xy)
        return float(self.gradient @ xy+self.roof_offset)

    def roof_height(self, family, t, offset=0):
        xy = self.point(family, t, 21.9, offset, 3)[:2]
        if family == "north":
            main = self.profiles["sixth-occupied"]["families"][family]
            full = self.profiles["sixth-full-slab"]["families"][family]
            if t < main["t"][0]:
                left, right = np.asarray(full["xy"][0]), np.asarray(main["xy"][0])
                axis = right-left
                height = self.roof_top(right)-.15
                return float(22.2+(height-22.2)*((xy-left) @ axis)/(axis @ axis))
        return self.roof_top(xy)-.15

    def knots(self, family, band):
        knots = {float(t) for row in self.bands[band] for t in row["families"][family]["t"]}
        if family == "north" and band == 2:
            knots.add(0.)
        if family == "north" and band == 3:
            knots.add(self.profiles["sixth-full-slab"]["families"][family]["t"][0])
        if band == 3 and self.folded_roof is not None:
            knots.update(self.folded_roof.extra_stations(self, family))
        return sorted(knots)

    def domain(self, family, band):
        length = self.lengths[family]
        low, high = BAND_RANGES[band]
        if band == 3:
            knots = self.knots(family, band)
            return Polygon([(knots[0]*length, low), (length, low),
                *[(t*length, self.roof_height(family, t)) for t in knots[::-1]]])
        left = [(row["families"][family]["t"][0]*length, row["datum"]) for row in self.bands[band]]
        if family == "north" and band == 2:
            return Polygon([(0, 18.), (length, 18.), (length, 21.9), (left[-1][0], 21.9), (0, 18.3)])
        return Polygon([(left[0][0], low), (length, low), (length, high), *left[::-1]])

    def polygon_at(self, band, z, offset=0):
        points = []
        for family in FAMILIES:
            a, b, fraction = self.rows(band, z)
            minimum = a["families"][family]["t"][0]*(1-fraction)+b["families"][family]["t"][0]*fraction
            knots = sorted({minimum, 1., *[t for t in self.knots(family, band) if minimum < t < 1]})
            points.extend(self.point(family, t, z, offset, band)[:2] for t in knots[:-1])
        return Polygon(points)

    def glass_interval(self, band, z):
        a, b, fraction = self.rows(band, z)
        if band == 2:
            source = np.asarray(read("result/blender/saw270/structure/roof-source-controls.json")["regions"][1]["commonDesignCampusXY"])
        elif band == 3:
            source = np.asarray(self.plan["upperGlass"])
        else:
            return None
        values = []
        for row in (a, b):
            data = row["families"]["rear"]
            line = LineString(data["xy"])
            positions = [line.project(shapely.Point(point))/line.length for point in (source[0], source[-1])]
            values.append(sorted(positions))
        return np.asarray(values[0])*(1-fraction)+np.asarray(values[1])*fraction


def reference_paths(plan):
    row = next(row for row in plan["profiles"] if row["name"] == "ground-retained")
    return {family: np.asarray(row["families"][family]["xy"]) for family in FAMILIES if family != "return"}


def project(points, path, edge=None):
    points, path = np.asarray(points), np.asarray(path)
    lengths = np.linalg.norm(np.diff(path, axis=0), axis=1)
    cumulative = np.r_[0, np.cumsum(lengths)]
    best = np.full(len(points), np.inf)
    result = np.zeros((len(points), 3))
    edges = range(len(path)-1) if edge is None else [edge]
    for index in edges:
        tangent = (path[index+1]-path[index])/lengths[index]
        normal = np.array([-tangent[1], tangent[0]])
        relative = points[:, :2]-path[index]
        along, depth = relative @ tangent, relative @ normal
        error = np.abs(depth)+np.maximum(-along, 0)+np.maximum(along-lengths[index], 0)
        take = error < best
        result[take] = np.column_stack([along+cumulative[index], depth, points[:, 2]])[take]
        best[take] = error[take]
    return result, best


def classify(name, points, refs):
    if "canopy" in name:
        return "central"
    for token, family in [("north_fold", "north"), ("central_return", "central"), ("glazed_notch", "notch"), ("south_fold", "south"), ("rear_", "rear")]:
        if token in name:
            return family
    centroid = np.mean(points, axis=0)[None, :]
    return min(refs, key=lambda family: float(project(centroid, refs[family])[1][0]))


def opaque_holes(obj, refs, family, edge=None):
    coordinates, _ = project(world(obj), refs[family], edge)
    pieces = []
    for face in obj["polygons"]:
        polygon = Polygon(coordinates[face][:, [0, 2]])
        if polygon.is_valid and polygon.area > 1e-8:
            pieces.append(polygon)
    mask = shapely.set_precision(unary_union(pieces), 1e-6)
    minimum, _, maximum, _ = mask.bounds
    knots = sorted({minimum, maximum, *coordinates[:, 0].tolist()})
    top = []
    for u in knots:
        hit = mask.intersection(LineString([[u, -1], [u, 40]]))
        if not hit.is_empty:
            top.append([u, hit.bounds[3]])
    envelope = Polygon([[top[0][0], 0], [top[-1][0], 0], *top[::-1]])
    return shapely.set_precision(envelope.difference(mask), 1e-6), (minimum, maximum), mask.area


def glass_cut(envelope, band):
    if band not in (2, 3):
        return Polygon()
    low, high = BAND_RANGES[band]
    length = envelope.lengths["rear"]
    left, right = [], []
    for z in np.linspace(low, high, 3) if band == 2 else [21.9, 28.]:
        interval = envelope.glass_interval(band, z)
        left.append([interval[0]*length, z])
        right.append([interval[1]*length, z])
    return Polygon([*left, *right[::-1]])



def cap_bearing_ranges(envelope, family, band, minimum, maximum):
    if band == 3:
        return []
    key = (family, band)
    if key not in envelope.bearing_cache and (abs(minimum) > 1e-8 or abs(maximum-envelope.lengths[family]) > 1e-8):
        envelope.bearing_cache[key] = cap_bearing_ranges(envelope, family, band, 0., envelope.lengths[family])
    if key in envelope.bearing_cache:
        return [(max(minimum, a), min(maximum, b), height) for a, b, height in envelope.bearing_cache[key] if min(maximum, b)-max(minimum, a) > 1e-8]
    cap_name, thickness = [("lowRooflights", .02), ("T01Structure", .18), ("T02Structure", .18)][band]
    cap = shapely.geometry.shape(envelope.plan["roofCaps"][cap_name])
    high = BAND_RANGES[band][1]
    length = envelope.lengths[family]
    def covered(u):
        point = shapely.Point(envelope.point(family, u/length, high, -.115, band)[:2])
        return cap.covers(point) and cap.boundary.distance(point) > 1e-7
    stations = np.linspace(minimum, maximum, max(3, int((maximum-minimum)/.15)+1))
    flags = [covered(u) for u in stations]
    breaks = [minimum]
    states = [flags[0]]
    for i in range(len(stations)-1):
        if flags[i] == flags[i+1]:
            continue
        a, b = stations[i], stations[i+1]
        for _ in range(32):
            middle = (a+b)/2
            if covered(middle) == flags[i]:
                a = middle
            else:
                b = middle
        breaks.append((a+b)/2)
        states.append(flags[i+1])
    breaks.append(maximum)
    return [(a, b, high-thickness) for (a, b), state in zip(pairwise(breaks), states) if state and b-a > 1e-6]


def wall_mesh(name, family, band, mask, envelope, materials, material_indices=None):
    """Triangulate the source wall domain; only its true boundaries get sides."""
    if mask.is_empty or mask.area < 1e-9:
        return None
    length = envelope.lengths[family]
    min_u, min_z, max_u, max_z = mask.bounds
    uk = sorted({min_u, max_u, *[t*length for t in envelope.knots(family, band) if min_u < t*length < max_u], *np.arange(min_u, max_u, 1.25)})
    zk = sorted({min_z, max_z, *[row["datum"] for row in envelope.bands[band] if min_z < row["datum"] < max_z], *np.arange(min_z, max_z, 1.25)})
    uv, triangles, lookup = [], [], {}
    def vertex(point):
        key = tuple(np.round(point, 6))
        if key not in lookup:
            lookup[key] = len(uv)
            uv.append(list(key))
        return lookup[key]
    for ua, ub in pairwise(uk):
        for za, zb in pairwise(zk):
            cell = mask.intersection(box(ua, za, ub, zb))
            for polygon in polygons(cell):
                for triangle in shapely.constrained_delaunay_triangles(polygon).geoms:
                    p = np.asarray(triangle.exterior.coords[:-1])
                    if triangle.area < 1e-10:
                        continue
                    if np.cross(np.r_[p[1]-p[0], 0], np.r_[p[2]-p[0], 0])[2] < 0:
                        p = p[::-1]
                    ids = [vertex(point) for point in p]
                    if len(set(ids)) == 3:
                        triangles.append(ids)
    if not triangles:
        return None
    # Adjacent GEOS cells can suppress different collinear boundary vertices.
    # Split their grid edges with a centroid fan, retaining every shared node.
    vertical, horizontal = {}, {}
    for index, (u, z) in enumerate(uv):
        vertical.setdefault(round(u, 6), []).append(index)
        horizontal.setdefault(round(z, 6), []).append(index)
    conformed = []
    for triangle in triangles:
        boundary = []
        for ia, ib in zip(triangle, triangle[1:]+triangle[:1]):
            a, b = np.asarray(uv[ia]), np.asarray(uv[ib])
            candidates = vertical.get(round(a[0], 6), []) if abs(a[0]-b[0]) < 1e-6 else horizontal.get(round(a[1], 6), []) if abs(a[1]-b[1]) < 1e-6 else []
            edge = b-a
            length2 = edge @ edge
            if length2 < 1e-18:
                continue
            intermediate = []
            for index in candidates:
                fraction = (np.asarray(uv[index])-a) @ edge/length2
                if 1e-7 < fraction < 1-1e-7:
                    intermediate.append((fraction, index))
            boundary.extend([ia, *[index for _, index in sorted(intermediate)]])
        if len(boundary) == 3:
            conformed.append(triangle)
        else:
            centre = vertex(np.mean([uv[index] for index in triangle], axis=0))
            conformed.extend([centre, a, b] for a, b in zip(boundary, boundary[1:]+boundary[:1]))
    triangles = conformed
    edges = Counter()
    for triangle in triangles:
        for a, b in zip(triangle, triangle[1:]+triangle[:1]):
            edges[tuple(sorted((a, b)))] += 1
    invalid = [edge for edge, count in edges.items() if count == 1 and mask.boundary.distance(LineString([uv[edge[0]], uv[edge[1]]]).interpolate(.5, normalized=True)) > 2e-5]
    assert not invalid, (name, band, "internal tessellation crack", len(invalid), [(uv[a], uv[b], float(np.linalg.norm(np.asarray(uv[a])-uv[b]))) for a, b in invalid[:5]])
    vertices = []
    for offset in (0., -.23):
        for u, z in uv:
            point = envelope.point(family, u/length, z, offset, band)
            if band == 3 and abs(z-envelope.roof_height(family, u/length)) < 2e-5:
                point[2] = envelope.roof_height(family, u/length, offset)
            vertices.append(point.tolist())
    count = len(uv)
    faces = [triangle[::-1] for triangle in triangles]+[[count+i for i in triangle] for triangle in triangles]
    # (u,z) positive faces point towards -normal, hence reversed outside.
    directed = {(min(a, b), max(a, b)): (a, b) for triangle in triangles for a, b in zip(triangle, triangle[1:]+triangle[:1])}
    for edge, multiplicity in edges.items():
        if multiplicity == 1:
            a, b = directed[edge]
            faces.append([a, b, count+b, count+a])
    return clean_mesh({"name": name, "vertices": vertices, "polygons": faces, "materials": materials,
        "materialIndices": [0]*len(faces) if material_indices is None else material_indices, "uvMode": "facade-metric", "family": family, "band": band})



def clean_mesh(record):
    """Weld one authored solid, removing collapsed faces at source step tips."""
    source = np.asarray(record["vertices"])
    vertices, lookup, mapping = [], {}, []
    for point in source:
        key = tuple(np.round(point, 7))
        if key not in lookup:
            lookup[key] = len(vertices)
            vertices.append(point.tolist())
        mapping.append(lookup[key])
    faces, slots = [], []
    old_slots = record.get("materialIndices", [0]*len(record["polygons"]))
    for face, slot in zip(record["polygons"], old_slots):
        ids = [mapping[i] for i in face]
        ids = [value for i, value in enumerate(ids) if i == 0 or value != ids[i-1]]
        if len(ids) > 1 and ids[0] == ids[-1]:
            ids = ids[:-1]
        if len(set(ids)) < 3:
            continue
        q = np.asarray([vertices[i] for i in ids])
        area = np.linalg.norm(np.sum(np.cross(q, np.roll(q, -1, axis=0)), axis=0))/2
        if area < 1e-11:
            continue
        faces.append(ids)
        slots.append(slot)
    record.update(vertices=vertices, polygons=faces, materialIndices=slots)
    return record


def beam_mesh(name, start, finish, width, depth, material, normal=None):
    start, finish = np.asarray(start, dtype=float), np.asarray(finish, dtype=float)
    direction = (finish-start)/np.linalg.norm(finish-start)
    if normal is None:
        axis = np.cross(direction, [0, 0, 1])
        if np.linalg.norm(axis) < .01:
            axis = np.cross(direction, [1, 0, 0])
        axis /= np.linalg.norm(axis)
        second = np.cross(direction, axis)
    else:
        second = np.asarray(normal)/np.linalg.norm(normal)
        axis = np.cross(second, direction)
        axis /= np.linalg.norm(axis)
    vertices = []
    for point in (start, finish):
        vertices.extend((point+axis*u*width/2+second*v*depth/2).tolist() for u, v in [(-1, -1), (1, -1), (1, 1), (-1, 1)])
    faces = [[3, 2, 1, 0], [4, 5, 6, 7]]
    faces.extend([i, (i+1)%4, 4+(i+1)%4, 4+i] for i in range(4))
    return {"name": name, "vertices": vertices, "polygons": faces, "materials": [material], "materialIndices": [0]*6}


def merge_meshes(name, records, materials):
    vertices, faces, indices = [], [], []
    for row in records:
        if row is None:
            continue
        first = len(vertices)
        vertices.extend(row["vertices"])
        faces.extend([[first+i for i in face] for face in row["polygons"]])
        indices.extend(row.get("materialIndices", [0]*len(row["polygons"])))
    return {"name": name, "vertices": vertices, "polygons": faces, "materials": materials, "materialIndices": indices, "worldMatrix": np.eye(4).tolist()}


def components(obj):
    parent = list(range(len(obj["vertices"])))
    def find(value):
        while parent[value] != value:
            parent[value] = parent[parent[value]]
            value = parent[value]
        return value
    for face in obj["polygons"]:
        root = find(face[0])
        for index in face[1:]:
            parent[find(index)] = root
    groups = {}
    for index in range(len(parent)):
        groups.setdefault(find(index), []).append(index)
    return list(groups.values())


def clip_convex_mesh(vertices, faces, normal, offset, keep_above):
    """Clip one source box/tube component and close its planar cut."""
    vertices = np.asarray(vertices)
    normal = np.asarray(normal)*(1 if keep_above else -1)
    offset *= 1 if keep_above else -1
    out, polygons_out, hits = [], [], []
    for face in faces:
        q = vertices[face]
        polygon = []
        for a, b in zip(q, np.roll(q, -1, axis=0)):
            da, db = normal @ a-offset, normal @ b-offset
            if da >= -1e-9:
                polygon.append(a)
            if (da >= 0) != (db >= 0):
                point = a+(b-a)*da/(da-db)
                polygon.append(point)
                hits.append(point)
        if len(polygon) >= 3:
            start = len(out)
            out.extend(np.asarray(polygon).tolist())
            polygons_out.append(list(range(start, start+len(polygon))))
    if len(hits) >= 3:
        n = normal/np.linalg.norm(normal)
        axis = np.cross(n, [0, 0, 1])
        if np.linalg.norm(axis) < .01:
            axis = np.cross(n, [1, 0, 0])
        axis /= np.linalg.norm(axis)
        second = np.cross(n, axis)
        hits = np.unique(np.round(hits, 8), axis=0)
        uv = np.column_stack([hits @ axis, hits @ second])
        hull = MultiPoint(uv).convex_hull
        if hull.geom_type == "Polygon" and hull.area > 1e-10:
            ids = [int(np.argmin(np.linalg.norm(uv-p, axis=1))) for p in hull.exterior.coords[:-1]]
            points = hits[ids]
            if np.dot(np.cross(points[1]-points[0], points[2]-points[0]), n) > 0:
                points = points[::-1]
            first = len(out)
            out.extend(points.tolist())
            polygons_out.append(list(range(first, first+len(points))))
    return out, polygons_out


def surface_mesh(name, polygon, height, material, bottom=None):
    vertices, faces = [], []
    for part in polygons(polygon):
        part = orient(part, sign=1.)
        for triangle in shapely.constrained_delaunay_triangles(part).geoms:
            xy = np.asarray(triangle.exterior.coords[:-1])
            if np.cross(np.r_[xy[1]-xy[0], 0], np.r_[xy[2]-xy[0], 0])[2] < 0:
                xy = xy[::-1]
            first = len(vertices)
            vertices.extend([[*point, height(*point)] for point in xy])
            faces.append([first, first+1, first+2])
            if bottom is not None:
                first = len(vertices)
                vertices.extend([[*point, bottom(*point)] for point in xy])
                faces.append([first+2, first+1, first])
        if bottom is not None:
            for ring in [part.exterior, *part.interiors]:
                for a, b in zip(ring.coords, list(ring.coords)[1:]):
                    first = len(vertices)
                    vertices.extend([[*a, bottom(*a)], [*b, bottom(*b)], [*b, height(*b)], [*a, height(*a)]])
                    faces.append([first, first+1, first+2, first+3])
    return {"name": name, "vertices": vertices, "polygons": faces, "materials": [material], "materialIndices": [0]*len(faces)}


def edge_proof(record):
    vertices = np.round(record["vertices"], 6)
    mapping, indices = {}, []
    for point in vertices:
        key = tuple(point)
        if key not in mapping:
            mapping[key] = len(mapping)
        indices.append(mapping[key])
    edges = Counter()
    for face in record["polygons"]:
        face = [indices[i] for i in face]
        clean = [value for index, value in enumerate(face) if index == 0 or value != face[index-1]]
        if len(clean) > 1 and clean[0] == clean[-1]:
            clean = clean[:-1]
        if len(set(clean)) < 3:
            continue
        for a, b in zip(clean, clean[1:]+clean[:1]):
            edges[tuple(sorted((a, b)))] += 1
    return {"vertices": len(mapping), "edges": len(edges), "boundaryEdges": sum(count == 1 for count in edges.values()), "nonManifoldEdges": sum(count > 2 for count in edges.values())}

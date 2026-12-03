"""Restore the stepped Clare Market limestone wing and its tall fan windows."""

from collections import defaultdict
from dataclasses import dataclass, replace
from hashlib import sha256
from math import cos, hypot, pi, radians, sin
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import (
    discard_unused_component_materials, geometry_policy_name, object_fingerprint,
    set_layer_hidden, update_scene,
)
from review_old_houghton286 import review_scene

BASE = ROOT / 'result/blender/v328-verified/LSE_campus_detailed_v328.blend'
BASE_SHA = '29aa360e96595ddaa1310287009c57300c6bc9b787326791480f45f54a1f85aa'
OUT = ROOT / 'result/blender/old-exterior329'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/old-exterior329/sources.json'
COLLECTION = 'OLD_EXTERIOR'
STATUS = 'passed-old-clare-return-reopen'
SITE = ROOT / 'result/blender/site_geometry.json'
PREFIX = 'OLD329_Clare_return_'
WALL_HEAD = 17.30
RETURN_HEAD = 24.30
RING = tuple(Vector((*point, 0)) for point in next(
    building for building in read(SITE)['buildings'] if building['code'] == 'OLD')['rings'][0])

SOURCE_STONE = 'OLD313_finish_OLD_V112_retained_'
WALL = SOURCE_STONE + 'Secondary_stone_facades'
WINDOW_DETAIL = {
    'Window_stone_lintels': 0, 'Window_stone_reveals': 0, 'Window_stone_sills': 1,
    'D5_V16_reveal_bead': 0, 'D5_V16_sill_end_return': 1, 'D5_V16_stone_sill_drip': 1,
    'D5_V17_lintel_inner_soffit': 0, 'D5_V17_sill_bearing': 1,
    'D5_V17_stepped_jamb_0': 0, 'D5_V17_stepped_jamb_1': 0,
}
GLASS_SOURCE = 'GLASS181_OLD_V112_retained_Window_glazing'
WINDOW_SOURCES = {SOURCE_STONE + name: fifth_sill for name, fifth_sill in WINDOW_DETAIL.items()}
WINDOW_SOURCES.update({name: fifth_sill for name, fifth_sill in (
    (GLASS_SOURCE, 0), ('OLD_V112_retained_Window_sash_frames', 0),
    ('OLD_V112_retained_D5_V16_glazing_seal', 0),
    ('OLD_V112_retained_D5_V17_sill_shadow_rebate', 1),
    ('OLD_V112_retained_D5_windows85_retained_Window_sash_bars', 0),
)})
# Parts of the retained fifth-storey sills project below the wall break.
UPPER_SILL_BOTTOM = 17.0
ARCHIVE = (WALL, *WINDOW_SOURCES)
STONE = 'OLD313_limestone_ashlar'
WARM_STONE = 'OLD313_limestone_ashlar_warm'
LIGHT_STONE = 'OLD313_limestone_ashlar_light'
DRESSING = 'OLD313_limestone_cut_stone'
INSET_STONE = 'OLD313_limestone_window_reveal'
STEEL = 'OLD321_Clare_cobalt_steel'
LOWER_GLASS = 'OLD321_Clare_lower_glass'
UPPER_GLASS = 'OLD321_Clare_upper_glass'
SHADE = 'OLD321_Clare_lower_recess_shade'
NAMES = {part: PREFIX + part for part in ('ashlar', 'stone_mouldings', 'stone_reveals',
                                         'blue_casements', 'window_glass', 'recess_shadows')}


@dataclass(frozen=True)
class Panel:
    edge: int
    origin: Vector
    right: Vector
    outward: Vector
    length: float
    head: float

    @classmethod
    def from_edge(cls, index):
        origin = RING[index + 1]
        span = RING[index] - origin
        right = span.normalized()
        return cls(index, origin, right, Vector((right.y, -right.x, 0)), span.length,
                   RETURN_HEAD if index == 4 else WALL_HEAD)

    def coordinates(self, position):
        delta = position - self.origin
        return delta.dot(self.right), delta.dot(self.outward), position.z

    def point(self, x, z, depth):
        return self.origin + self.right * x + self.outward * depth + Vector((0, 0, z))

    def end(self, x, z, depth):
        """Meet the old end plane or the adjoining return at each moulding depth."""
        at_left = abs(x) < 1e-7
        if not at_left and abs(x - self.length) > 1e-7:
            return self.point(x, z, depth)
        neighbor = Panel.from_edge(self.edge + (1 if at_left else -1))
        neighbor_depth = depth if neighbor.edge in (3, 4, 5) else 0
        shift = (neighbor_depth - depth * self.outward.dot(neighbor.outward)) / self.right.dot(neighbor.outward)
        return self.point(x + shift, z, depth)


PANELS = tuple(Panel.from_edge(index) for index in (5, 4, 3))
PANEL = {panel.edge: panel for panel in PANELS}


@dataclass(frozen=True)
class Opening:
    x: float
    width: float
    sill: float
    spring: float
    rise: float
    lights: int
    rows: int

    def inset(self, clearance):
        return replace(self, width=self.width - 2 * clearance, sill=self.sill + clearance,
                       spring=self.spring if self.rise else self.spring - clearance,
                       rise=self.rise - clearance if self.rise else 0)

    def outline(self):
        points = [(self.x - self.width / 2, self.sill), (self.x + self.width / 2, self.sill)]
        if not self.rise:
            return points + [(self.x + self.width / 2, self.spring), (self.x - self.width / 2, self.spring)]
        return points + [(self.x + self.width / 2 * cos(pi * i / 20), self.spring + self.rise * sin(pi * i / 20))
                         for i in range(21)]

    def sections(self):
        if self.rise:
            return [(self.sill, self.width / 2)] + [
                (self.spring + self.rise * sin(pi * i / 20), self.width / 2 * cos(pi * i / 20))
                for i in range(11)]
        return [(self.sill, self.width / 2), (self.spring, self.width / 2)]

    def span_at(self, z):
        profile = self.sections()
        for (lower, width), (upper, next_width) in zip(profile, profile[1:]):
            if lower - 1e-8 <= z <= upper + 1e-8:
                span = width + (next_width - width) * (z - lower) / (upper - lower)
                return (self.x - span, self.x + span)
        raise AssertionError((self, z))


def openings():
    wing = PANEL[3]
    recessed = PANEL[5]
    projected_x = [(pixel - 467) / 528 * wing.length for pixel in (592, 729, 866)]
    recessed_x = [(pixel - 85) / 383 * recessed.length for pixel in (145, 277, 410)]
    return {
        3: [Opening(x, *shape) for shape in (
            (1.82, 2.14, 6.29, .85, 5, 9), (1.32, 8.78, 11.66, 0, 4, 7),
            (1.33, 13.87, 15.47, 0, 4, 4),
        ) for x in projected_x],
        4: [],
        5: [Opening(x, *shape) for shape in (
            (.97, 2.14, 3.93, 0, 4, 4), (.97, 5.48, 7.32, 0, 4, 4),
            (1.03, 8.76, 11.75, 0, 4, 7), (.99, 13.84, 15.43, 0, 4, 4),
        ) for x in recessed_x],
    }


def connected_parts(obj):
    """The source mesh batches group each jamb, pane and original wall block as a solid."""
    roots = list(range(len(obj.data.vertices)))

    def root(vertex):
        while vertex != roots[vertex]:
            roots[vertex] = roots[roots[vertex]]
            vertex = roots[vertex]
        return vertex

    for edge in obj.data.edges:
        a, b = edge.vertices
        roots[root(a)] = root(b)
    parts = defaultdict(list)
    for vertex in obj.data.vertices:
        parts[root(vertex.index)].append(vertex.index)
    return parts.values()


def scope_vertices(obj):
    world = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
    is_wall = obj.name == WALL
    selected = set()
    counts = defaultdict(int)
    for indices in connected_parts(obj):
        points = [world[index] for index in indices]
        bottom, top = min(point.z for point in points), max(point.z for point in points)
        if not is_wall:
            limit = UPPER_SILL_BOTTOM if WINDOW_SOURCES[obj.name] else WALL_HEAD - .08
            if top > limit:
                continue
        for panel in PANELS:
            if not is_wall and panel.edge == 4 or top > panel.head + .0001:
                continue
            xs, depths, _ = zip(*(panel.coordinates(point) for point in points))
            if is_wall:
                same_plane = min(abs(min(depths)), abs(max(depths))) < .0001
                fits = (same_plane and max(abs(depth) for depth in depths) < .451
                        and min(xs) > -.0001 and max(xs) < panel.length + .0001
                        and max(xs) - min(xs) > .55)
            else:
                fits = (.15 < min(xs) <= max(xs) < panel.length - .15
                        and -.66 < min(depths) and max(depths) < .60)
            if fits:
                assert selected.isdisjoint(indices), (obj.name, panel.edge, bottom, top)
                selected.update(indices)
                counts[panel.edge] += 1
    assert counts and (set(counts) == {3, 4, 5} if is_wall else set(counts) == {3, 5}), (obj.name, counts)
    return selected, counts


def retained_replacement(source):
    selected, counts = scope_vertices(source)
    clone = source.copy()
    clone.data = source.data.copy()
    part = source.name.removeprefix(SOURCE_STONE)
    clone.name, clone.data.name = PREFIX + 'retained_' + part, PREFIX + 'retained_' + part
    editable = bmesh.new()
    editable.from_mesh(clone.data)
    bmesh.ops.delete(editable, geom=[vertex for vertex in editable.verts if vertex.index in selected], context='VERTS')
    editable.to_mesh(clone.data)
    editable.free()
    clone.data.update()
    removed = len(source.data.polygons) - len(clone.data.polygons)
    assert removed > 0 and len(clone.data.vertices) + len(selected) == len(source.data.vertices)
    retained_digest = face_digest(clone)
    assert retained_digest == face_digest(source, selected), source.name
    clone['webGeometrySource'] = geometry_policy_name(source)
    clone['destinationCollection'] = COLLECTION
    bpy.data.collections[COLLECTION].objects.link(clone)
    return clone, {
        'source': source.name, 'retained': clone.name, 'affectedPartsByEdge': {str(k): v for k, v in counts.items()},
        'removedFaces': removed, 'retainedFaces': len(clone.data.polygons), 'retainedFaceSha256': retained_digest,
    }


def face_digest(obj, removed=()):
    """Compare the original uncut faces with the clone, including per-corner UVs."""
    mesh = obj.data
    records = []
    for face in mesh.polygons:
        if any(index in removed for index in face.vertices):
            continue
        corners = tuple((tuple(mesh.vertices[mesh.loops[index].vertex_index].co),
                         tuple(tuple(layer.data[index].uv) for layer in mesh.uv_layers))
                        for index in face.loop_indices)
        start = min(range(len(corners)), key=corners.__getitem__)
        records.append((face.material_index, face.use_smooth, corners[start:] + corners[:start]))
    digest = sha256()
    for entry in sorted(records):
        digest.update(repr(entry).encode())
    return digest.hexdigest()


class Fabric:
    """Geometry batches retain real window cuts, metric UVs and reused materials."""

    def __init__(self, name, materials):
        self.name = NAMES[name]
        self.materials = materials
        self.vertices = []
        self.faces = []
        self.slots = []

    def face(self, points, material):
        points = tuple(points)
        unique = []
        for point in points:
            if not any((point - other).length < 1e-6 for other in unique):
                unique.append(point)
        if len(unique) < 3:
            return
        start = len(self.vertices)
        self.vertices.extend(unique)
        self.faces.append(tuple(range(start, start + len(unique))))
        self.slots.append(self.materials.index(material))

    def prism(self, panel, profile, back, front, material):
        start = len(self.vertices)
        profile = tuple(profile)
        signed_area = sum(x * z1 - x1 * z for (x, z), (x1, z1) in zip(profile, profile[1:] + profile[:1]))
        assert abs(signed_area) > 1e-8, (self.name, profile)
        if signed_area < 0:
            profile = profile[::-1]
        count = len(profile)
        self.vertices.extend(panel.end(x, z, depth) for depth in (back, front) for x, z in profile)
        self.faces.extend((tuple(range(start + count - 1, start - 1, -1)), tuple(range(start + count, start + count * 2))))
        self.faces.extend((start + i, start + (i + 1) % count, start + (i + 1) % count + count, start + i + count)
                          for i in range(count))
        self.slots.extend([self.materials.index(material)] * (count + 2))

    def block(self, panel, left, right, low, high, back, front, material):
        self.prism(panel, ((left, low), (right, low), (right, high), (left, high)), back, front, material)

    def finish(self):
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.vertices, [], self.faces)
        assert not mesh.validate(verbose=False)
        mesh.update()
        for name in self.materials:
            mesh.materials.append(bpy.data.materials[name])
        uv = mesh.uv_layers.new(name='Stone_and_steel_metric')
        for face, slot in zip(mesh.polygons, self.slots, strict=True):
            face.material_index = slot
            normal = face.normal
            axis = Vector((normal.y, -normal.x, 0))
            axis = axis.normalized() if axis.length > .01 else Vector((1, 0, 0))
            across = normal.cross(axis)
            for index in face.loop_indices:
                vertex = mesh.vertices[mesh.loops[index].vertex_index].co
                uv.data[index].uv = (vertex.dot(axis), vertex.dot(across))
        obj = bpy.data.objects.new(self.name, mesh)
        obj['destinationCollection'] = COLLECTION
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def courses(panel):
    # Lower beds have wider, recessed bevels. Upper joints are quieter. The
    # coordinates continue around the two visible corners of the same stonework.
    breaks = [(1.96 + .466 * i, .026, .049) for i in range(10)]
    breaks.extend((6.69 + .534 * i, .010, .018) for i in range(20) if 6.69 + .534 * i < min(17.13, panel.head))
    return [(0, 0), *[point for z, bevel, depth in breaks for point in (
        (z - bevel, .018), (z, .018 - depth), (z + bevel, .018))], (17.20, .018), (17.30, 0),
        *([(panel.head, 0)] if panel.head > WALL_HEAD else [])]


def wall_surface(panel, windows, masonry):
    beds = courses(panel)
    elevations = sorted({z for z, _ in beds} | {z for opening in windows for z, _ in opening.sections()})
    for lower, upper in zip(elevations, elevations[1:]):
        middle = (upper + lower) / 2
        if upper - lower < 1e-8:
            continue
        (z0, d0), (z1, d1) = next((a, b) for a, b in zip(beds, beds[1:]) if a[0] <= middle <= b[0])
        low_depth = d0 + (d1 - d0) * (lower - z0) / (z1 - z0)
        high_depth = d0 + (d1 - d0) * (upper - z0) / (z1 - z0)
        row = sorted((opening for opening in windows if opening.sill < middle < opening.spring + opening.rise),
                     key=lambda opening: opening.x)
        low = [(0., 0.), *[p.span_at(lower) for p in row], (panel.length, panel.length)]
        high = [(0., 0.), *[p.span_at(upper) for p in row], (panel.length, panel.length)]
        for index, ((start_low, finish_low), (start_high, finish_high)) in enumerate(zip(
                ((a[1], b[0]) for a, b in zip(low, low[1:])), ((a[1], b[0]) for a, b in zip(high, high[1:])))):
            assert start_low <= finish_low and start_high <= finish_high
            shade = (int(z0 / .47) * 3 + panel.edge * 13 + index * 11) % 29
            colour = WARM_STONE if shade in (1, 2, 3) else LIGHT_STONE if shade == 23 else STONE
            masonry.face((panel.end(start_low, lower, low_depth), panel.end(finish_low, lower, low_depth),
                          panel.end(finish_high, upper, high_depth), panel.end(start_high, upper, high_depth)), colour)


def trim_course(panel, profile, batch, material):
    for (z0, depth0), (z1, depth1) in zip(profile, profile[1:]):
        batch.face((panel.end(0, z0, depth0), panel.end(panel.length, z0, depth0),
                    panel.end(panel.length, z1, depth1), panel.end(0, z1, depth1)), material)


def arch_stones(panel, opening, batch):
    angles = (0, 18, 36, 55, 78, 102, 125, 144, 162, 180)
    for index, (left, right) in enumerate(zip(angles, angles[1:])):
        first = radians(left + .48 if left else left)
        last = radians(right - .48 if right < 180 else right)
        arc = tuple(first + i * (last - first) / 4 for i in range(5))
        inside = [(opening.x + (opening.width / 2 + .005) * cos(t), opening.spring + (opening.rise + .004) * sin(t))
                  for t in arc]
        inside[0] = (inside[0][0], inside[0][1] + .002)
        outside = [(opening.x + 1.20 * cos(t), opening.spring + (2.03 if index == 4 else 1.77) * sin(t))
                   for t in reversed((first, last))]
        batch.prism(panel, (*inside, *outside), -.02, .071 if index == 4 else .053,
                    DRESSING if index in (3, 4, 5) else STONE)


def connect_rings(panel, batch, front, rear, front_depth, rear_depth, material):
    count = len(front)
    for i in range(count):
        j = (i + 1) % count
        batch.face((panel.point(*front[i], front_depth), panel.point(*front[j], front_depth),
                    panel.point(*rear[j], rear_depth), panel.point(*rear[i], rear_depth)), material)


def glazing(panel, opening, dressing, reveals, steel, panes, recess):
    face = opening.outline()
    chamfer = opening.inset(.083)
    rim = chamfer.outline()
    connect_rings(panel, reveals, face, rim, .021, -.228, DRESSING)
    connect_rings(panel, reveals, rim, rim, -.228, -.518, INSET_STONE)
    padding = .041 if opening.rise else .033
    inset = chamfer.inset(padding)
    aperture = inset.outline()
    for i in range(len(rim)):
        j = (i + 1) % len(rim)
        steel.prism(panel, (rim[i], rim[j], aperture[j], aperture[i]), -.389, -.324, STEEL)
    material = LOWER_GLASS if opening.sill < 8 else UPPER_GLASS
    panes.face((panel.point(x, z, -.377) for x, z in aperture), material)
    recess.face((panel.point(x, z, -.518) for x, z in rim), SHADE)
    left, right = inset.x - inset.width / 2, inset.x + inset.width / 2
    for column in range(1, opening.lights):
        x = left + inset.width * column / opening.lights
        half = .018 if column % 2 else .023
        steel.block(panel, x - half, x + half, inset.sill, inset.spring, -.392, -.311, STEEL)
    for row in range(1, opening.rows):
        z = inset.sill + (inset.spring - inset.sill) * row / opening.rows
        half = .015 if row != opening.rows // 2 else .027
        steel.block(panel, left, right, z - half, z + half, -.392, -.304, STEEL)
    if opening.rise:
        steel.block(panel, left, right, inset.spring - .032, inset.spring + .024, -.393, -.3, STEEL)
        for index in range(1, 6):
            angle = pi * index / 6
            end = Vector((inset.x + inset.width / 2 * cos(angle), inset.spring + inset.rise * sin(angle)))
            start = Vector((inset.x + .19 * cos(angle), inset.spring + .17 * sin(angle)))
            vector = (end - start).normalized()
            perpendicular = Vector((-vector.y, vector.x)) * .015
            steel.prism(panel, (start + perpendicular, start - perpendicular, end - perpendicular, end + perpendicular),
                        -.391, -.306, STEEL)
        inner_arc = Opening(inset.x, .39, inset.spring - .07, inset.spring, .171, 1, 1)
        outer_arc = replace(inner_arc, width=.451, rise=.198)
        inner, outer = inner_arc.outline()[2:], outer_arc.outline()[2:]
        for a, b, c, d in zip(outer, outer[1:], inner, inner[1:]):
            steel.prism(panel, (a, b, d, c), -.391, -.309, STEEL)
        arch_stones(panel, opening, dressing)
    else:
        x0, x1 = opening.x - opening.width / 2, opening.x + opening.width / 2
        dressing.block(panel, x0 - .11, x1 + .11, opening.sill - .117, opening.sill - .022, -.053, .137, DRESSING)
        dressing.block(panel, x0 - .05, x1 + .05, opening.spring + .033, opening.spring + .110, -.045, .056, STONE)


def architecture():
    masonry = Fabric('ashlar', (STONE, WARM_STONE, LIGHT_STONE))
    dressing = Fabric('stone_mouldings', (STONE, DRESSING))
    reveals = Fabric('stone_reveals', (DRESSING, INSET_STONE))
    steel = Fabric('blue_casements', (STEEL,))
    panes = Fabric('window_glass', (LOWER_GLASS, UPPER_GLASS))
    recess = Fabric('recess_shadows', (SHADE,))
    for panel in PANELS:
        windows = openings()[panel.edge]
        wall_surface(panel, windows, masonry)
        trim_course(panel, ((.43, .013), (.46, .063), (.98, .063), (1.015, .089), (1.033, .018)), dressing, STONE)
        trim_course(panel, ((1.78, .018), (1.82, .095), (1.88, .134), (1.98, .134), (2.01, .106), (2.04, .018)),
                    dressing, DRESSING)
        trim_course(panel, ((13.08, .018), (13.12, .12), (13.31, .12), (13.36, .168), (13.43, .168), (13.47, .018)),
                    dressing, DRESSING)
        trim_course(panel, ((15.80, .018), (15.86, .08), (15.93, .102), (16.31, .102), (16.37, .178),
                             (16.48, .265), (16.56, .345), (16.68, .345), (16.74, .28), (16.79, .263), (16.83, .018)),
                    dressing, DRESSING)
        if panel.edge != 4:
            for opening in windows:
                glazing(panel, opening, dressing, reveals, steel, panes, recess)
            for fraction in (.075, .35, .65, .925):
                x = panel.length * fraction
                dressing.block(panel, x - .10, x + .10, 15.77, 16.39, .074, .166, DRESSING)
    return [part.finish() for part in (masonry, dressing, reveals, steel, panes, recess)]


def provenance():
    record = read(REFERENCES)
    inputs = [REFERENCES, *[ROOT / ref['path'] for ref in record['references'] if 'path' in ref]]
    return record, {str(path.relative_to(ROOT)): sha(path) for path in inputs}


def set_visibility(added, revised):
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        obj.hide_render = revised
        set_layer_hidden(obj, revised)
    for obj in added:
        obj.hide_render = not revised
        set_layer_hidden(obj, not revised)
    update_scene()


def visible_bvh(objects):
    points, faces = [], []
    for obj in objects:
        if obj.type != 'MESH' or obj.hide_render:
            continue
        offset = len(points)
        points.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        faces.extend(tuple(offset + index for index in polygon.vertices) for polygon in obj.data.polygons)
    return BVHTree.FromPolygons(points, faces)


def hit_depth(tree, panel, x, z, start=.80, distance=1.6):
    point, normal, _, _ = tree.ray_cast(panel.point(x, z, start), -panel.outward, distance)
    if point is None:
        return None, None
    return panel.coordinates(point)[1], normal.dot(panel.outward)


def expected_course(panel, z):
    profile = courses(panel)
    (z0, d0), (z1, d1) = next((a, b) for a, b in zip(profile, profile[1:]) if a[0] < z < b[0])
    slope = (d1 - d0) / (z1 - z0)
    return d0 + slope * (z - z0), 1 / hypot(1, slope)


def verify_fit():
    """Check the actual reopened façade in the accepted campus workspace."""
    collection = bpy.data.collections[COLLECTION]
    objects = {part:bpy.data.objects[name] for part, name in NAMES.items()}
    assert all(set(obj.users_collection) == {collection} and not obj.hide_render for obj in objects.values())
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    assert len(objects['window_glass'].data.polygons) == 21
    assert not any(node.type == 'TEX_IMAGE' for obj in objects.values() for material in obj.data.materials
                   for node in material.node_tree.nodes)
    canopy = visible_bvh([objects['stone_mouldings']])
    whole = visible_bvh(collection.all_objects)
    glass_tree = visible_bvh([objects['window_glass']])
    window_probes = 0
    for edge, windows in openings().items():
        panel = PANEL[edge]
        for opening in windows:
            x = opening.x + .044
            z = opening.sill + (opening.spring - opening.sill) * .24
            depth, normal = hit_depth(glass_tree, panel, x, z)
            assert depth is not None and abs(depth + .377) < .00005 and normal > .999, (edge, opening, depth)
            depth, _ = hit_depth(whole, panel, x, z)
            assert depth is not None and depth < -.28, (edge, opening, depth)
            if opening.rise:
                z = opening.spring + .51 * opening.rise
                apex, normal = hit_depth(glass_tree, panel, opening.x + .057, z)
                assert apex is not None and abs(apex + .377) < .00005 and normal > .999
                depth, _ = hit_depth(whole, panel, opening.x + .057, z)
                assert depth is not None and depth < -.28, (edge, opening, depth)
                z = opening.spring + opening.rise + .19
                masonry, _ = hit_depth(canopy, panel, opening.x + .03, z)
                assert masonry is not None and .05 < masonry < .08
            window_probes += 1 + bool(opening.rise)
    corner_probes = 0
    for panel in PANELS:
        for fraction in (.019, .981):
            for z in (2.41, 4.81, 7.91, 12.41, 14.61, 16.98):
                expected_depth, expected_normal = expected_course(panel, z)
                depth, normal = hit_depth(whole, panel, panel.length * fraction, z, .65, .85)
                assert depth is not None and abs(depth - expected_depth) < .00006, (panel.edge, fraction, z, depth)
                assert abs(normal - expected_normal) < .002, (panel.edge, fraction, z, normal)
                corner_probes += 1
    for left, right in zip(PANELS, PANELS[1:]):
        for z, depth in ((2.04, .018), (13.36, .168), (16.61, .345)):
            assert (left.end(left.length, z, depth) - right.end(0, z, depth)).length < .00005
    return {
        'projectedArchedBays': 3, 'recessedRectangularBays': 3, 'newOpenings': 21,
        'glazingAndFanProbes': window_probes, 'returnMasonryProbes': corner_probes,
        'wallRunMetres': round(sum(panel.length for panel in PANELS), 3),
        'reportedGlazingSetbackMetres': .377,
    }


def vector_to_web(point):
    return [round(point.x, 6), round(point.z, 6), round(-point.y, 6)]


def gallery_views():
    panel = PANEL[3]
    return {
        'arches': {'position': vector_to_web(panel.point(2.9, 3.7, 10.0)),
                   'target': vector_to_web(panel.point(4.2, 8.1, .03)), 'fov': 58},
        'return': {'position': vector_to_web(panel.point(-7.0, 2.55, 9.65)),
                   'target': vector_to_web(panel.point(.8, 7.0, .03)), 'fov': 58},
    }


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()


def build():
    open_base()
    OUT.mkdir(parents=True, exist_ok=True)
    initial_images = set(bpy.data.images.keys())
    initial_materials = set(bpy.data.materials.keys())
    retained, source_changes = zip(*(retained_replacement(bpy.data.objects[name]) for name in ARCHIVE))
    authored = architecture()
    added = [*retained, *authored]
    set_visibility(added, True)
    fit = verify_fit()
    assert set(bpy.data.images.keys()) == initial_images and set(bpy.data.materials.keys()) == initial_materials
    bpy.data.libraries.write(str(COMPONENT), set(added), fake_user=True, compress=True)
    reference, hashes = provenance()
    views = gallery_views()
    triangle_counts = {}
    for obj in [*added, *(bpy.data.objects[name] for name in ARCHIVE)]:
        obj.data.calc_loop_triangles()
        triangle_counts[obj.name] = len(obj.data.loop_triangles)
    write(OUT / 'audit.json', {
        'version': 329, 'building': 'OLD', 'destinationCollection': COLLECTION,
        'baselineSha256': BASE_SHA, 'componentPath': str(COMPONENT.relative_to(ROOT)),
        'componentSha256': sha(COMPONENT), 'addedObjects': [obj.name for obj in added],
        'archivedObjects': list(ARCHIVE), 'changedObjects': [],
        'addedFingerprints': {obj.name: object_fingerprint(obj) for obj in added},
        'replacementMaterialBindings': {obj.name: list(obj.data.materials.keys()) for obj in added},
        'nativeSourceObjects': {obj.name: source['source'] for obj, source in zip(retained, source_changes, strict=True)},
        'webGeometrySources': {obj.name: obj['webGeometrySource'] for obj in retained},
        'sourceHashes': hashes, 'sources': reference['references'], 'sourceChanges': source_changes,
        'scope': reference['scope'], 'registration': reference['registration'], 'limitations': reference['limitations'],
        'fit': fit, 'addedImages': [], 'newMaterialGraphs': {},
        'authoredTriangles': sum(triangle_counts[obj.name] for obj in authored),
        'netRawTriangles': sum(triangle_counts[obj.name] for obj in added) - sum(triangle_counts[n] for n in ARCHIVE),
        'gallerySuggestions': [{'code': 'OLD', 'name': 'old-clare-return',
                                'label': 'Clare Market侧翼与三联拱窗', 'view': views['return']}],
        'nativeViews': views,
    })
    print('OLD_329_BUILT', fit, flush=True)


def review():
    open_base()
    audit = read(OUT / 'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    collection = bpy.data.collections[COLLECTION]
    images = set(bpy.data.images.keys())
    materials = set(bpy.data.materials.keys())
    original = {obj.name: object_fingerprint(obj) for obj in collection.all_objects}
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source, loaded):
        assert set(source.objects) == set(audit['addedObjects']) and not source.images
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        collection.objects.link(obj)
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    discard_unused_component_materials(materials, audit)
    assert set(bpy.data.images.keys()) == images and set(bpy.data.materials.keys()) == materials
    for change in audit['sourceChanges']:
        source = bpy.data.objects[change['source']]
        selected, _ = scope_vertices(source)
        assert face_digest(source, selected) == face_digest(bpy.data.objects[change['retained']]) == change['retainedFaceSha256']
    set_visibility(loaded.objects, True)
    assert verify_fit() == audit['fit']
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in original.items())

    panel = PANEL[3]
    scene = review_scene(collection, {'frame': {'right': list(panel.right), 'outward': list(panel.outward)}})
    scene.camera.data.type = 'PERSP'
    scene.camera.data.sensor_fit = 'VERTICAL'
    scene.render.engine = 'CYCLES'
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1030, 870
    # A neutral model floor keeps the otherwise all-building native comparison grounded.
    model_floor = bpy.data.meshes.new('OLD329 review floor')
    model_floor.from_pydata([(-130, -120, -.035), (65, -120, -.035), (65, 20, -.035), (-130, 20, -.035)], [], [(0, 1, 2, 3)])
    model_floor.materials.append(bpy.data.materials[STONE])
    scene.collection.objects.link(bpy.data.objects.new(model_floor.name, model_floor))
    views = {}
    for view_name, view in gallery_views().items():
        scene.camera.data.angle_y = radians(view['fov'])
        x, z, north = view['position']
        scene.camera.location = x, -north, z
        x, z, north = view['target']
        scene.camera.rotation_euler = (Vector((x, -north, z)) - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
        for phase in ('before', 'after'):
            set_visibility(loaded.objects, phase == 'after')
            path = OUT / f'{phase}-{view_name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True, scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    write(OUT / 'fresh-process-verification.json', {
        'status': STATUS, 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': sha(COMPONENT), 'fit': audit['fit'], 'addedImages': [],
        'protectedExteriorObjects': len(original), 'views': views,
    })
    print('OLD_329_REOPEN_VERIFIED', audit['fit'], flush=True)


if __name__ == '__main__':
    build()

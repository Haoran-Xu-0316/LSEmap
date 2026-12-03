"""Register the Bush House north wings and connect their Aldwych footway."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_lincoln_square324 import contains, signed_area
from refine_street326 import Batch, COLLECTION, DOWN, Frontage, GRADE, SITE, STREET, campus, screen_faces


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v326-verified/LSE_campus_detailed_v326.blend'
BASE_SHA = '0284f9c237c725245a1b06edc852e7b921b06d12b52a1a50358ace24f61e9601'
OUT = ROOT / 'result/blender/aldwych327'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/aldwych327/sources.json'
PREFIX = 'BUSH327_'
CENTRE_WALLS = 'BUSH326_retained_outer_context'
CENTRE_ROOF = 'Context_way/25904239_roof'
CENTRE_PAVING = 'BUSH326_aldwych_paving'
CENTRE_PROTECTED = ('BUSH326_portland_ashlar', 'BUSH326_window_metal', CENTRE_PAVING, STREET)
CENTRE_EDGES = (2, 3, 4, 35, 36, 37)
PAVEMENT = (STREET, CENTRE_PAVING, 'SITE217_mapped_footway_edge',
            'SITE316_footway_outside_Grange_Court',
            'SITE321_asphalt_footways_without_duplicate_Remnant_crossing')
MAIN_ROWS = ((8.08, 10.14), (10.99, 13.11), (14.17, 16.30), (17.36, 19.46), (20.97, 22.65))
ATTIC_ROWS = ((24.70, 26.36), (27.50, 29.18))
TERRACE = 23.78
ROOF_BASE = 30.60
ATTIC_SETBACK = .78


@dataclass(frozen=True)
class Edge:
    a: Vector
    b: Vector
    start_mitre: Vector
    end_mitre: Vector

    @property
    def length(self):
        return (self.b - self.a).length

    def point(self, along, offset, z):
        fraction = along / self.length
        xy = self.a.lerp(self.b, fraction) + offset * self.start_mitre.lerp(self.end_mitre, fraction)
        return (xy.x, xy.y, z)


@dataclass(frozen=True)
class Wing:
    label: str
    osm: str
    ring: tuple
    facade: tuple
    return_edges: tuple
    first_bay_at_court: bool

    @property
    def roof(self):
        return f'Context_{self.osm}_roof'

    @property
    def retired_edges(self):
        return {index for index, _ in self.facade} | {index for index, _ in self.return_edges}

    def wall(self, index):
        return f'Context_{self.osm}_wall_0_{index}'

    def edge(self, index):
        count = len(self.ring)
        start, end = self.ring[index], self.ring[(index + 1) % count]

        def offset(node):
            left, right = (node - 1) % count, node
            before = normal(self.ring[left], self.ring[node])
            after = normal(self.ring[node], self.ring[(node + 1) % count])
            # At a boundary with a retained wall, intersect its original plane.
            a = float(left in self.retired_edges)
            b = float(right in self.retired_edges)
            shared = before.dot(after)
            if a == b:
                return (before+after)/(1+shared)
            if shared > .88:
                return Vector((0,0))
            return (before * (a - shared * b) + after * (b - shared * a)) / (1 - shared**2)

        return Edge(start, end, offset(index), offset((index + 1) % count))


@dataclass(frozen=True)
class Opening:
    edge: Edge
    left: float
    right: float
    bottom: float
    top: float
    face: float = 0
    depth: float = .26
    columns: int = 3
    rows: int = 3
    sill_rise: float = 0


def normal(a, b):
    direction = (b - a).normalized()
    return Vector((-direction.y, direction.x))


def footprints(frame):
    records = {row['id']: row for row in read(SITE)['buildings']}
    specs = (
        ('east', 'way/386209467', ((8, 6), (9, 4), (10, 3)), ((6, 2), (7, 0)), True),
        ('west', 'way/445266956', ((7, 5), (8, 4), (9, 4)), ((10, 0), (0, 2)), False),
    )
    return tuple(Wing(label, osm, tuple(frame.local(Vector((*point, 0))).xy
                                      for point in records[osm]['rings'][0]), facade, returns, inner_first)
                 for label, osm, facade, returns, inner_first in specs)


def protected_state():
    return {name: object_fingerprint(bpy.data.objects[name]) for name in CENTRE_PROTECTED}


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return campus()


def materials():
    names = {'stone': 'stone', 'trim': 'trim', 'course': 'course', 'reveal': 'reveal',
             'iron': 'iron', 'glass': 'glass', 'paving': 'paving', 'granite': 'grain', 'slate': 'slate'}
    return {role: bpy.data.materials['BUSH326_' + source] for role, source in names.items()}


def batch(frame, name, finishes):
    result = Batch(frame, name, finishes)
    result.name = PREFIX + name
    return result


def face(mesh, role, edge, a, b, z0, z1, depth):
    if b - a < .0001 or z1 - z0 < .0001:
        return
    mesh.face(role, [edge.point(x, depth, z) for x, z in ((a, z0), (a, z1), (b, z1), (b, z0))])


def profile(mesh, role, edge, a, b, section):
    for (d0, z0), (d1, z1) in zip(section, section[1:]):
        mesh.face(role, [edge.point(x, d, z) for x, d, z in
                         ((a, d0, z0), (a, d1, z1), (b, d1, z1), (b, d0, z0))])


def make_opening(stone, windows, opening):
    o = opening
    outer = [o.edge.point(x, o.face, z) for x, z in
             ((o.left, o.bottom), (o.left, o.top), (o.right, o.top), (o.right, o.bottom))]
    inset = o.face - o.depth
    inner = [o.edge.point(x, inset, z) for x, z in
             ((o.left, o.bottom), (o.left, o.top), (o.right, o.top), (o.right, o.bottom))]
    for i in range(4):
        j = (i + 1) % 4
        # A threshold fills the bottom reveal of the two entry openings.
        if i != 3 or not o.sill_rise:
            stone.face('reveal', [outer[i], outer[j], inner[j], inner[i]])
    lower = o.bottom + o.sill_rise
    face(windows, 'glass', o.edge, o.left, o.right, lower, o.top, inset)
    # The transoms sit behind the mullions, avoiding coincident faces at crossings.
    half = .026 if o.depth < .5 else .044
    for i in range(o.rows+1):
        z = lower + (o.top-lower)*i/o.rows
        face(windows, 'iron', o.edge, o.left, o.right, max(lower,z-half), min(o.top,z+half), inset+.013)
    for i in range(o.columns + 1):
        x = o.left + (o.right - o.left) * i / o.columns
        face(windows, 'iron', o.edge, max(o.left,x-half), min(o.right,x+half), lower, o.top, inset+.019)


def wall(stone, windows, edge, lower, upper, openings, depth=0):
    """Mesh the stone around precise holes, then add one recessed pane per opening."""
    courses = sorted({lower, upper, *(z for o in openings for z in (o.bottom, o.top))})
    for z0, z1 in zip(courses, courses[1:]):
        row = sorted((o for o in openings if o.bottom <= z0 and o.top >= z1), key=lambda o: o.left)
        end = 0
        role = 'course' if z1 <= .58 else 'stone'
        for opening in row:
            face(stone, role, edge, end, opening.left, z0, z1, depth)
            end = opening.right
        face(stone, role, edge, end, edge.length, z0, z1, depth)
    for opening in openings:
        make_opening(stone, windows, opening)
        if 1 < opening.bottom < TERRACE and opening.depth < .5:
            profile(stone, 'trim', edge, opening.left-.085, opening.right+.085,
                    ((depth-.008, opening.bottom-.094), (depth+.096, opening.bottom-.080),
                     (depth+.096, opening.bottom-.015), (depth-.008, opening.bottom-.007)))


def threshold(stone, door, label):
    o = door
    if label == 'east':
        section = ((.054, GRADE), (.054, GRADE+.150), (-.28, GRADE+.150),
                   (-.28, GRADE+.300), (-o.depth, GRADE+.300))
    else:
        section = ((.058, GRADE), (-.42, o.bottom+o.sill_rise), (-o.depth, o.bottom+o.sill_rise))
    profile(stone, 'granite', o.edge, o.left, o.right, section)


def cornices(stone, edge):
    for section in (
        ((-.008, 7.38), (.15, 7.43), (.28, 7.59), (.28, 7.76), (-.008, 7.79)),
        ((-.008, 20.51), (.085, 20.55), (.085, 20.68), (-.008, 20.70)),
        ((-.008, 23.30), (.15, 23.36), (.29, 23.54), (.29, 23.71),
         (.21, TERRACE), (-ATTIC_SETBACK, TERRACE)),
        ((-ATTIC_SETBACK-.008, 30.29), (-.66, 30.35), (-.60, 30.49), (-.60, ROOF_BASE),
         (-ATTIC_SETBACK, ROOF_BASE)),
    ):
        profile(stone, 'trim', edge, 0, edge.length, section)


def balustrade(stone, edge, centres, pitch):
    rail = ((.11, 24.30), (.19, 24.36), (.19, 24.44), (.04, 24.45))
    profile(stone, 'trim', edge, 0, edge.length, rail)
    for centre in centres:
        half = pitch * .30
        a, b = centre - half, centre + half
        for index in range(5):
            x = a + (b-a)*(index+.5)/5
            profile(stone, 'stone', edge, x-.065, x+.065,
                    ((.087, TERRACE), (.126, 23.89), (.091, 24.06), (.113, 24.33)))
        face(stone, 'course', edge, centre-pitch/2, a, TERRACE, 24.31, .105)
        face(stone, 'course', edge, b, centre+pitch/2, TERRACE, 24.31, .105)


def window_row(edge, centres, zrange, width, depth=0):
    return [Opening(edge, x-width/2, x+width/2, *zrange, face=depth) for x in centres]


def wing_facade(stone, windows, wing):
    bay_index = 0
    probes, doors = [], []
    for index, count in wing.facade + wing.return_edges:
        edge = wing.edge(index)
        porch = (index, count) in wing.facade
        pitch = edge.length/max(count, 1)
        centres = [pitch*(i+.5) for i in range(count)]
        main = [o for band in MAIN_ROWS for o in window_row(edge, centres, band, 1.32)]
        attic = [o for band in ATTIC_ROWS for o in window_row(edge, centres, band, 1.20, -ATTIC_SETBACK)]
        for x in centres:
            if not porch:
                main += window_row(edge, [x], (1.28, 4.75), 1.38)
                continue
            sequence = bay_index if wing.first_bay_at_court else 12-bay_index
            bay_index += 1
            wide = sequence % 2 == 1
            if sequence == 1:
                width, rise = (1.75, .300) if wing.label == 'east' else (1.66, .094)
                door = Opening(edge, x-width/2, x+width/2, GRADE, 5.13, depth=.91,
                               columns=2, rows=2, sill_rise=rise)
                main += [door, *window_row(edge, [x], (5.55, 6.84), width)]
                doors.append(door)
                threshold(stone, door, wing.label)
            elif wide:
                main += window_row(edge, [x], (.77, 3.92), 2.14)
                main += window_row(edge, [x], (4.43, 6.81), 2.14)
            else:
                main += window_row(edge, [x], (1.11, 3.19), 1.01)
                main += window_row(edge, [x], (4.68, 6.81), 1.01)
            if wide:
                for flank in (x-1.39, x+1.39):
                    profile(stone, 'trim', edge, flank-.14, flank+.14,
                            ((-.015, .47), (.19, .47), (.19, .62), (.105, .80),
                             (.105, 6.98), (.22, 7.11), (.22, 7.30), (-.015, 7.30)))
        wall(stone, windows, edge, -.035, TERRACE, main)
        wall(stone, windows, edge, TERRACE, ROOF_BASE, attic, -ATTIC_SETBACK)
        cornices(stone, edge)
        balustrade(stone, edge, centres, pitch)
        if not centres:
            face(stone, 'course', edge, 0, edge.length, TERRACE, 24.31, .105)
        probes += main + attic
    assert bay_index == 13 and len(doors) == 1
    return probes, doors[0]


def centre_returns(stone, frame):
    # Remove the OSM proxy volumes that covered the surveyed open courts.
    ring = [frame.local(point).xy for point in frame.ring]
    for start, end in ((2, 5), (35, 38)):
        a, b = ring[start], ring[end]
        n = normal(a, b)
        edge = Edge(a, b, n, n)
        face(stone, 'stone', edge, 0, edge.length, -.035, 27.45, 0)
        profile(stone, 'trim', edge, 0, edge.length,
                ((-.008, 26.47), (.15, 26.54), (.24, 26.77), (.24, 26.99), (-.008, 27.03)))


def mesh_without(source, indices, owner, name):
    mesh = source.data.copy()
    mesh.name = name
    editor = bmesh.new()
    editor.from_mesh(mesh)
    editor.faces.ensure_lookup_table()
    bmesh.ops.delete(editor, geom=[editor.faces[i] for i in indices], context='FACES')
    editor.to_mesh(mesh)
    editor.free()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.matrix_world = source.matrix_world.copy()
    owner.objects.link(obj)
    return obj


def retained_walls(owner):
    source = bpy.data.objects[CENTRE_WALLS]
    removed = Counter(poly for index in CENTRE_EDGES for poly in
                      screen_faces(bpy.data.objects[f'Context_way/25904239_wall_0_{index}']))
    selected = [i for i, poly in enumerate(screen_faces(source)) if poly in removed]
    assert Counter(screen_faces(source, selected)) == removed
    return mesh_without(source, selected, owner, PREFIX+'retained_context')


def cross(a, b):
    return a.x*b.y - a.y*b.x


def inside(point, polygon, epsilon=0):
    """The input triangles and courtyard pockets are convex and counterclockwise."""
    return all(cross(b-a, point-a) >= -epsilon for a, b in zip(polygon, polygon[1:]+polygon[:1]))


def positive(points):
    return points if signed_area(points) >= 0 else points[::-1]


def centre_roof_selection(frame):
    obj = bpy.data.objects[CENTRE_ROOF]
    ring = [frame.local(point).xy for point in frame.ring]
    courts = [positive([ring[i] for i in group]) for group in ((2, 3, 4, 5), (35, 36, 37, 38))]
    points = [frame.local(obj.matrix_world @ v.co).xy for v in obj.data.vertices]
    return [p.index for p in obj.data.polygons
            if any(all(inside(points[i], court, .00055) for i in p.vertices) for court in courts)]


def inset_wing_roof(wing, frame, owner):
    source = bpy.data.objects[wing.roof]
    mesh = source.data.copy()
    mesh.name = PREFIX + wing.label + '_slate_roof'
    offsets = {}
    for index in wing.retired_edges:
        edge = wing.edge(index)
        offsets[index] = edge.point(0, -ATTIC_SETBACK, 0)
        offsets[(index + 1) % len(wing.ring)] = edge.point(edge.length, -ATTIC_SETBACK, 0)
    for vertex in mesh.vertices:
        old = frame.local(source.matrix_world @ vertex.co)
        end = next((point for index, point in offsets.items()
                    if (old.xy - wing.ring[index]).length < .00009), None)
        if end is not None:
            vertex.co = source.matrix_world.inverted() @ frame.world(*end[:2], old.z)
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    obj.matrix_world = source.matrix_world.copy()
    owner.objects.link(obj)
    return obj


def ground_triangles(frame):
    """Read the accepted surface faces near the south side of the carriageway."""
    result = {}
    for name in PAVEMENT:
        obj = bpy.data.objects[name]
        coords = [frame.local(obj.matrix_world @ v.co) for v in obj.data.vertices]
        obj.data.calc_loop_triangles()
        accepted = []
        for triangle in obj.data.loop_triangles:
            points = [coords[i] for i in triangle.vertices]
            if (min(p.x for p in points) > 67 or max(p.x for p in points) < -66
                    or min(p.y for p in points) > 23 or max(p.y for p in points) < -19
                    or max(abs(p.z-GRADE) for p in points) > .008):
                continue
            plane = [p.xy for p in points]
            if signed_area(plane) > 1e-8:
                accepted.append(plane)
        result[name] = accepted
    return result


def profile_y(line, x):
    for a, b in zip(line, line[1:]):
        if a.x-.00002 <= x <= b.x+.00002:
            return a.y + (b.y-a.y)*(x-a.x)/(b.x-a.x)
    raise ValueError(f'Outside the registered frontage: {x:.4f}')


def kerb(road, start, end):
    # Guide stations identify the southern carriageway where the asphalt also
    # contains junction branches, crossing cut-outs and isolated slab margins.
    guide = [Vector(point) for point in ((-65,-7.45),(-55,-3.13),(-40,1.83),(-25,5.14),
                                          (-14,6.14),(0,6.94),(13,6.75),(25,5.66),
                                          (40,3.36),(55,0),(66,-3.4))]
    stations = sorted({start, end} | {p.x for tri in road for p in tri if start < p.x < end})
    points = []
    for x in stations:
        expected = profile_y(guide, x)
        edges = []
        for tri in road:
            hits = [a.y+(b.y-a.y)*(x-a.x)/(b.x-a.x) for a, b in zip(tri, tri[1:]+tri[:1])
                    if min(a.x, b.x) <= x <= max(a.x, b.x) and abs(a.x-b.x) > 1e-6]
            if len(hits) >= 2 and max(hits)-min(hits) > .00005:
                edges.append((min(hits), max(hits)))
        runs = []
        for a, b in sorted(edges):
            if runs and a < runs[-1][1]+.0004:
                runs[-1][1] = max(runs[-1][1], b)
            else:
                runs.append([a, b])
        boundary = [a for a, b in runs if abs(a-expected) < 1.12 and b-a > 2.0]
        if boundary:
            points.append(Vector((x, min(boundary))))
    assert points and abs(points[0].x-start) < .00001 and abs(points[-1].x-end) < .00001
    plain = []
    for point in points:
        if len(plain) > 1 and abs(cross(plain[-1]-plain[-2], point-plain[-2])) < .000045:
            plain[-1] = point
        elif not plain or (point-plain[-1]).length > .00004:
            plain.append(point)
    assert len(plain) >= 6, len(plain)
    return plain


def pavement_outlines(frame, wings, surfaces):
    east, west = wings
    right_kerb = kerb(surfaces[STREET], frame.right-.53, east.ring[0].x)
    left_kerb = kerb(surfaces[STREET], west.ring[7].x, frame.left+.53)
    left_wall = [*west.ring[7:11], Vector((-21.31,-1.62)), Vector((frame.left-.11,-1.62)),
                 Vector((frame.left+.02,.004)), Vector((left_kerb[-1].x,.004))]
    right_wall = [Vector((right_kerb[0].x,.004)), Vector((frame.right-.02,.004)),
                  Vector((frame.right+.12,-.51)), Vector((21.10,-.51)), *east.ring[8:], east.ring[0]]
    return ((left_wall, left_kerb), (right_wall, right_kerb))


def footway(frame, paving, wings):
    existing = ground_triangles(frame)
    for wall_line, road_line in pavement_outlines(frame, wings, existing):
        outline = [*wall_line, *reversed(road_line)]
        edge = [Vector((p.x, p.y-.15)) for p in road_line] + list(reversed(road_line))
        limits = (wall_line[0].x, wall_line[-1].x)
        available = [p for triangles in existing.values() for p in triangles
                     if min(v.x for v in p) < limits[1] and max(v.x for v in p) > limits[0]]
        vertices, faces = [], []
        for polygon in [outline, edge, *available]:
            faces.append(tuple(range(len(vertices), len(vertices)+len(polygon))))
            vertices.extend(polygon)
        coords, _, triangles, *_ = delaunay_2d_cdt(vertices, [], faces, 0, .000015)
        spatial = defaultdict(list)
        for tri in available:
            for cell in grid_cells(tri):
                spatial[cell].append(tri)
        for triangle in triangles:
            points = positive([coords[i] for i in triangle])
            mid = sum(points, Vector((0,0)))/3
            if not contains(mid, outline) or any(inside(mid, tri) for tri in spatial[math.floor(mid.x/3),math.floor(mid.y/3)]):
                continue
            if signed_area(points) > 1e-7:
                paving.face('granite' if contains(mid,edge) else 'paving', [(x,y,GRADE) for x,y in points])


def archive_names(wings):
    return (CENTRE_WALLS, CENTRE_ROOF, *(wing.roof for wing in wings),
            *(wing.wall(i) for wing in wings for i in sorted(wing.retired_edges)))


def archive(names):
    for name in names:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)


def clip_overlap(subject, clip):
    result = [(p.x,p.y) for p in subject]
    boundary = [(p.x,p.y) for p in clip]
    for a, b in zip(boundary, boundary[1:]+boundary[:1]):
        kept = []
        dx, dy = b[0]-a[0], b[1]-a[1]
        for p, q in zip(result, result[1:]+result[:1]):
            da = dx*(p[1]-a[1])-dy*(p[0]-a[0])
            db = dx*(q[1]-a[1])-dy*(q[0]-a[0])
            if da >= 0:
                kept.append(p)
            if (da >= 0) != (db >= 0):
                t = da/(da-db)
                kept.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
        result = kept
    if len(result) < 3:
        return 0, 0
    perimeter = list(zip(result, result[1:]+result[:1]))
    area = abs(sum(p[0]*q[1]-p[1]*q[0] for p,q in perimeter))/2
    span = max(math.dist(p,q) for p in result for q in result)
    return area, 2*area/span if span else 0


def grid_cells(points):
    x0, y0 = map(min, zip(*points))
    x1, y1 = map(max, zip(*points))
    return ((x, y) for x in range(math.floor(x0/3), math.floor(x1/3)+1)
            for y in range(math.floor(y0/3), math.floor(y1/3)+1))


def verify_pavement(frame, wings, hit):
    surfaces = ground_triangles(frame)
    old = [tri for rows in surfaces.values() for tri in rows]
    cells = defaultdict(set)
    for i, tri in enumerate(old):
        for cell in grid_cells(tri):
            cells[cell].add(i)
    obj = bpy.data.objects[PREFIX+'aldwych_flagstones']
    coords = [frame.local(obj.matrix_world @ v.co) for v in obj.data.vertices]
    assert max(abs(p.z-GRADE) for p in coords) < .00002
    max_overlap, max_overlap_width = 0, 0
    for face in obj.data.polygons:
        tri = positive([coords[i].xy for i in face.vertices])
        neighbors = {index for cell in grid_cells(tri) for index in cells[cell]}
        for index in neighbors:
            area, width = clip_overlap(tri, old[index])
            max_overlap = max(max_overlap, area)
            max_overlap_width = max(max_overlap_width, width)
    # Geometry in the saved Blender mesh is single-precision world metres.
    assert max_overlap_width < .00006, (max_overlap, max_overlap_width)
    paving_rays, near_road_rays, max_step = 0, 0, 0
    for wall_line, kerb_line in pavement_outlines(frame, wings, surfaces):
        start, end = wall_line[0].x+.23, wall_line[-1].x-.23
        for n in range(29):
            x = start+(end-start)*n/28
            near, far = profile_y(wall_line,x), profile_y(kerb_line,x)
            for fraction in (.06, .20, .35, .51, .69, .83, .96):
                y = near + (far-near)*fraction
                name, pos = hit((x,y,.195), DOWN, .27)
                assert name in {*PAVEMENT, PREFIX+'aldwych_flagstones'}, (x,y,name)
                max_step = max(max_step, abs(pos.z-GRADE))
                paving_rays += 1
            name, pos = hit((x,far+.62,.195), DOWN, .27)
            assert name in {STREET, 'SITE321_asphalt_footways_without_duplicate_Remnant_crossing'}, (x,far,name)
            assert abs(pos.z-GRADE) < .00003
            near_road_rays += 1
    assert max_step < .0031, max_step
    return {'footwayGradeMetres': GRADE, 'pavingSurfaceProbes': paving_rays,
            'carriagewayGradeProbes': near_road_rays, 'largestStepMetres': round(max_step, 5),
            'maxPreexistingPavingIntersectionSquareMetres': round(max_overlap, 6),
            'maxPavingEdgeRoundoffMetres': round(max_overlap_width, 6),
            'newFootwayAreaSquareMetres': round(sum(face.area for face in obj.data.polygons), 4)}


def verify_fit():
    frame = Frontage()
    wings = footprints(frame)
    scene, graph = campus()
    assert all(bpy.data.objects[name].hide_render and bpy.data.objects[name].hide_get()
               for name in archive_names(wings))

    def hit(point, direction, distance):
        okay, pos, _, _, obj, _ = scene.ray_cast(graph, frame.world(*point), direction, distance=distance)
        return (obj.name,frame.local(pos)) if okay else (None,None)

    wanted = Counter(poly for index in CENTRE_EDGES for poly in
                     screen_faces(bpy.data.objects[f'Context_way/25904239_wall_0_{index}']))
    original = bpy.data.objects[CENTRE_WALLS]
    expected = Counter(record for outline, record in zip(screen_faces(original),screen_faces(original, shading=True),strict=True)
                       if outline not in wanted)
    assert Counter(screen_faces(bpy.data.objects[PREFIX+'retained_context'], shading=True)) == expected
    old_roof = bpy.data.objects[CENTRE_ROOF]
    discarded = set(centre_roof_selection(frame))
    roof = bpy.data.objects[PREFIX+'centre_roof_over_retained_plan']
    remaining = [p.index for p in old_roof.data.polygons if p.index not in discarded]
    assert Counter(screen_faces(roof, shading=True)) == Counter(screen_faces(old_roof, remaining, shading=True))

    court_rays = 0
    for x, at_y in ((-18,-3.54), (18,-2.44)):
        for y in (at_y-1.5, at_y-4, at_y-7):
            name, _ = hit((x,y,33), DOWN, 24)
            assert name is None, (x,y,name)
            court_rays += 1
        for z in (7.4, 12.2, 20.1):
            name, _ = hit((x,at_y+3,z), -frame.normal, 10)
            assert name is None, (x,z,name)
            court_rays += 1

    surface_names = (PREFIX+'portland_stone', PREFIX+'metal_casements')
    surface_trees = [BVHTree.FromObject(bpy.data.objects[name], graph) for name in surface_names]
    opening_rays, screened_apertures, sill_rays = 0, 0, {}
    class ReadOpenings:
        """Record the constructed vertex positions without creating a second mesh."""
        def face(self, *_):
            pass
    empty = ReadOpenings()
    for wing in wings:
        apertures, door = wing_facade(empty, empty, wing)
        for o in apertures:
            at = (o.right-o.left)*.19 + o.left
            z = (o.top-o.bottom)*.25 + o.bottom
            point = o.edge.point(at, o.face+.54, z)
            window = o.edge.point(at, o.face-o.depth, z)
            direction = frame.world(*window) - frame.world(*point)
            name, _ = hit(point, direction.normalized(), direction.length+.05)
            assert name in (surface_names[1], 'SITE232_Campus_crowns_outside_selected_LIF_trees'), (wing.label, point, name)
            if name != surface_names[1]:
                stone_hit, glass_hit = [tree.ray_cast(frame.world(*point), direction.normalized(), direction.length+.05)[3]
                                        for tree in surface_trees]
                assert glass_hit is not None and (stone_hit is None or glass_hit < stone_hit), (wing.label, point)
                screened_apertures += 1
            opening_rays += 1
        depths = (.035,-.18,-.52) if wing.label == 'east' else (.04,-.20,-.55)
        levels = []
        for depth in depths:
            x,y,_ = door.edge.point((door.left+door.right)/2,depth,0)
            name, pos = hit((x,y,.75), DOWN, .8)
            assert name == PREFIX+'portland_stone', (wing.label, depth, name)
            levels.append(round(pos.z-GRADE,4))
        expected_steps = (.15,.15,.30) if wing.label == 'east' else (.0035,.0507,.094)
        assert max(abs(a-b) for a,b in zip(levels, expected_steps, strict=True)) < .002, levels
        sill_rays[wing.label] = levels

    count = 0
    for obj in bpy.data.collections[COLLECTION].objects:
        if not obj.name.startswith(PREFIX):
            continue
        if obj.name in {PREFIX+'portland_stone', PREFIX+'metal_casements', PREFIX+'aldwych_flagstones'}:
            obj.data.calc_loop_triangles()
            count += len(obj.data.loop_triangles)
        for material in obj.data.materials:
            if material.node_tree:
                assert not any(node.type == 'TEX_IMAGE' and node.image for node in material.node_tree.nodes)
    assert 2400 < count < 12000, count
    return {
        'northWindowAxes': {wing.label: sum(count for _, count in wing.facade) for wing in wings},
        'wingFrontageMetres': {wing.label: round(sum(wing.edge(index).length for index, _ in wing.facade),4)
                              for wing in wings},
        'glazingOpeningProbes': opening_rays, 'treeScreenedOpeningProbes': screened_apertures,
        'openCourtProbes': court_rays,
        'retainedCentreAndContextWallFaces': sum(expected.values()),
        'retainedCentreRoofFaces': len(remaining), 'retiredProxyRoofFaces': len(discarded),
        'wingThresholdRiseProbesMetres': sill_rays, 'frontageTriangles': count, 'newImageTextures': 0,
        **verify_pavement(frame, wings, hit),
    }


def camera_views(frame):
    return (
        ('aldwych-north-front', frame.world(frame.center+.80,35.0,10.8), frame.world(frame.center,-4.0,13.2), 12.2),
        ('aldwych-footway-transition', frame.world(36,10.8,5.35), frame.world(12.5,-.8,8.5), 21),
    )


def gallery_views(frame):
    def web(point):
        return [round(point.x,5), round(point.z,5), round(-point.y,5)]
    views = {name:{'position':web(eye),'target':web(target),
                   'fov':round(math.degrees(2*math.atan(18*840/(1380*lens))),2)}
             for name,eye,target,lens in camera_views(frame)}
    return [{'code':'CAMPUS','name':'bush-house-aldwych-wings','label':'Bush House两翼与Aldwych步行道',
             'view':views['aldwych-north-front']},
            {'code':'CAMPUS','name':'bush-house-aldwych-footway','label':'Aldwych东翼街面',
             'view':views['aldwych-footway-transition']}]


def build():
    OUT.mkdir(parents=True, exist_ok=True)
    open_base()
    preserved = protected_state()
    owner = bpy.data.collections[COLLECTION]
    frame = Frontage()
    wings = footprints(frame)
    existing = materials()
    stone = batch(frame, 'portland_stone', existing)
    windows = batch(frame, 'metal_casements', existing)
    paving = batch(frame, 'aldwych_flagstones', existing)
    for wing in wings:
        wing_facade(stone, windows, wing)
    centre_returns(stone, frame)
    footway(frame, paving, wings)
    assert paving.faces
    source_roof = bpy.data.objects[CENTRE_ROOF]
    objects = [stone.finish(owner), windows.finish(owner), paving.finish(owner), retained_walls(owner),
               mesh_without(source_roof, centre_roof_selection(frame), owner, PREFIX+'centre_roof_over_retained_plan'),
               *(inset_wing_roof(wing,frame,owner) for wing in wings)]
    archived = archive_names(wings)
    archive(archived)
    assert protected_state() == preserved
    fit = verify_fit()
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    references = read(SOURCES)
    hashes = {row['path']: sha(ROOT/row['path']) for row in references if row.get('path')}
    assert all(hashes[row['path']] == row['sha256'] for row in references if row.get('path'))
    hashes[str(SOURCES.relative_to(ROOT))] = sha(SOURCES)
    write(OUT/'audit.json', {
        'version':327, 'building':'CONTEXT', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA, 'componentPath':str(COMPONENT.relative_to(ROOT)),
        'componentSha256':sha(COMPONENT), 'changedObjects':[], 'archivedObjects':list(archived),
        'addedObjects':[obj.name for obj in objects],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'replacementMaterialBindings':{obj.name:[m.name for m in obj.data.materials] for obj in objects},
        'newMaterialGraphs':{}, 'sourceHashes':hashes, 'sources':references, 'fit':fit,
        'protectedGeometryFingerprints':preserved,
        'scope':'North East and North West Wing exterior along Aldwych, its open colonnade courts, and the south footway along the wings.',
        'limitations':['The architect’s elevation fixes the bay counts and course order. OSM fixes the frontage chords. The reveal, cornice, attic setback and pavement are image-registered approximations within the accepted model datum.',
                       'The North East Wing threshold has two surveyed risers. The photographed North West Wing ramp rise is estimated.'],
        'gallerySuggestions':gallery_views(frame),
    })
    print('ALDWYCH327_BUILT', fit, flush=True)


def render_views():
    source, _ = campus()
    frame = Frontage()
    review = bpy.data.scenes.new('Aldwych north wings review')
    for obj in source.objects:
        if obj.type != 'MESH' or obj.hide_render or obj.hide_get():
            continue
        bounds = [frame.local(obj.matrix_world@Vector(corner)) for corner in obj.bound_box]
        if (max(p.x for p in bounds) < -115 or min(p.x for p in bounds) > 115
                or max(p.y for p in bounds) < -65 or min(p.y for p in bounds) > 80):
            continue
        review.collection.objects.link(obj)
    camera = bpy.data.objects.new('Aldwych review camera', bpy.data.cameras.new('Aldwych review camera'))
    review.collection.objects.link(camera)
    review.camera = camera
    world = bpy.data.worlds.new('Aldwych review daylight')
    world.use_nodes = True
    sky = world.node_tree.nodes.get('Background')
    sky.inputs['Color'].default_value = (.65,.74,.91,1)
    sky.inputs['Strength'].default_value = .59
    review.world = world
    light = bpy.data.lights.new('Aldwych review sun','SUN')
    light.energy, light.angle = 2.25, .11
    sun = bpy.data.objects.new('Aldwych review sun',light)
    review.collection.objects.link(sun)
    sun.rotation_euler = Vector((.41,-.57,-.91)).to_track_quat('-Z','Y').to_euler()
    review.render.engine = 'CYCLES'
    review.cycles.samples, review.cycles.use_denoising = 12, True
    review.render.threads_mode = 'FIXED'
    review.render.threads = 2
    review.render.resolution_x, review.render.resolution_y = 1380, 840
    review.render.resolution_percentage = 100
    review.render.image_settings.file_format = 'PNG'
    bpy.context.window.scene = review
    views = {}
    for name, eye, target, lens in camera_views(frame):
        camera.location = eye
        camera.rotation_euler = (target-eye).to_track_quat('-Z','Y').to_euler()
        camera.data.lens = lens
        path = OUT/(name+'.png')
        review.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=review.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def review():
    open_base()
    audit = read(OUT/'audit.json')
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert audit['gallerySuggestions'] == gallery_views(Frontage())
    assert all(sha(ROOT/path) == digest for path,digest in audit['sourceHashes'].items())
    initial_images = set(bpy.data.images.keys())
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (source,target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = list(source.objects)
    owner = bpy.data.collections[COLLECTION]
    for obj in target.objects:
        owner.objects.link(obj)
        for i, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        bpy.context.view_layer.update()
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name], obj.name
    archive(audit['archivedObjects'])
    fit = verify_fit()
    assert fit == audit['fit'] and set(bpy.data.images.keys()) == initial_images
    assert protected_state() == audit['protectedGeometryFingerprints']
    views = render_views()
    write(OUT/'fresh-process-verification.json', {
        'status':'passed-aldwych-wings-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA, 'componentSha256':audit['componentSha256'], 'fit':fit, 'views':views,
    })
    print('ALDWYCH327_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

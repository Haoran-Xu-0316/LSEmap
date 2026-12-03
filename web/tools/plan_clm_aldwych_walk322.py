"""Clip the photographed Clement House footway against the native campus mesh footprint."""

import json
import math
from pathlib import Path

from shapely import constrained_delaunay_triangles, get_parts, make_valid, set_precision
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

WEST, EAST = 94.50, 148.20
CROSSING_X = 144.45
FACADE = (
    (94.50, -148.75), (99.459, -148.12), (104.35, -150.49),
    (112.91, -153.60), (123.01, -154.96), (129.71, -154.88),
    (135.0, -154.82), (141.0, -154.83), (148.20, -154.07),
)
DOOR_ORIGIN = (101.5576, -148.9347)
DOOR_RIGHT = (.8998045, -.4362931)
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
ISLAND = 'SITE211_Strand_forecourt_stone_courses'
TREE = '03_PUBLIC_REALM_Plane_tree_trunk'
TREE_PIT = (96.196, -153.023)
ROUTE = ((101.20, -150.80), (101.03, -152.20), (104.00, -152.80),
         (107.00, -155.00), (112.00, -156.00), (117.00, -157.00),
         (122.00, -158.00), (127.00, -158.00), (132.00, -159.00),
         (137.00, -160.00), (140.40, -159.04), (144.45, -159.07))

def footprint(faces):
    polygons = [Polygon([p[:2] for p in face]) for face in faces if len(face) >= 3]
    return set_precision(unary_union([p for p in polygons if p.is_valid and p.area > .00002]), .00001)


def interpolate(points, x):
    for (left, a), (right, b) in zip(points, points[1:]):
        if left <= x <= right:
            return a + (b-a) * (x-left) / (right-left)
    return points[0 if x < points[0][0] else -1][1]


def clamp(value):
    return max(0., min(1., value))


def grade(x, y, edges):
    road_edge = interpolate(edges, x)
    crossing = clamp((2.55-abs(x-CROSSING_X))/1.2)
    z = .089 - .063 * crossing * clamp(1 - (y-road_edge)/1.65)
    dx, dy = x-DOOR_ORIGIN[0], y-DOOR_ORIGIN[1]
    ux, uy = DOOR_RIGHT
    across, depth = dx*ux+dy*uy, dx*uy-dy*ux
    door = clamp((1.64-abs(across))/.54) * clamp(1 - max(0, depth-1.50)/3.28)
    return z - door*(z+.0495)


def polygons(geometry):
    for part in get_parts(geometry):
        if part.geom_type == 'Polygon' and part.area > .00002:
            yield orient(part, sign=1)


def faces(geometry, material, edges, delta=0):
    rows = []
    for poly in polygons(set_precision(make_valid(geometry),.0001).simplify(.0002,preserve_topology=True)):
        parts = (poly,) if not poly.interiors and len(poly.exterior.coords) <= 5 else polygons(
            constrained_delaunay_triangles(poly))
        for part in parts:
            vertices = [[round(x, 5), round(y, 5), round(grade(x, y, edges)+delta, 5)]
                        for x, y in tuple(part.exterior.coords)[:-1]]
            rows.append([material, vertices])
    return rows


def road_edges(road):
    nodes = {WEST, EAST, CROSSING_X-2.55, CROSSING_X-1.35, CROSSING_X,
             CROSSING_X+1.35, CROSSING_X+2.55}
    nodes.update(WEST + n * .55 for n in range(1, int((EAST-WEST)/.55)+1))
    for poly in polygons(road):
        nodes.update(x for x, y in poly.exterior.coords if WEST < x < EAST and -169 < y < -154)
    return [(x, road.intersection(LineString(((x,-174),(x,-148)))).bounds[3]) for x in sorted(nodes)]


def stone_courses(tread, edges):
    # Rows follow the building approach. Their stagger and colour changes stay subtle at map scale.
    origin, angle = (115, -155), -13
    rotated = rotate(tread,-angle,origin=origin)
    lo_x, lo_y, hi_x, hi_y = rotated.bounds
    width, rise, joint = .94, .57, .008
    rows = []
    for row in range(math.floor(lo_y/rise), math.ceil(hi_y/rise)):
        y = row*rise
        offset = .48*width*(row%2)
        for col in range(math.floor((lo_x-offset)/width), math.ceil((hi_x-offset)/width)):
            x = col*width+offset
            cell = rotated.intersection(box(x,y,x+width,y+rise))
            if cell.area <= .0001:
                continue
            face = cell.intersection(box(x+joint/2,y+joint/2,x+width-joint/2,y+rise-joint/2))
            palette = (0, 1, 1, 2, 1, 3, 0, 1)
            shade = palette[(41*row+13*col+row*col)%len(palette)]
            rows.extend(faces(rotate(cell,angle,origin=origin), 'joint', edges, -.0017))
            rows.extend(faces(rotate(face,angle,origin=origin), f'slab_{shade}', edges))
    return rows


def build_plan(raw):
    layers = {name:footprint(items) for name, items in raw.items()}
    road, island = layers.pop(ROAD), layers.pop(ISLAND)
    layers.pop(TREE)
    edges = road_edges(road)
    outline = Polygon([*FACADE, *reversed(edges)])
    assert outline.is_valid
    occupied = unary_union([road, island, *layers.values()])
    pavement = outline.difference(occupied)
    frontage = LineString(FACADE[:6])
    apron = pavement.intersection(frontage.buffer(.87,cap_style='flat',join_style='mitre'))
    curb_line = LineString(edges)
    curb = pavement.intersection(curb_line.buffer(.205,cap_style='flat',join_style='mitre'))
    pit = rotate(box(TREE_PIT[0]-.91,TREE_PIT[1]-.83,TREE_PIT[0]+.91,TREE_PIT[1]+.83),
                 -13,origin=TREE_PIT).intersection(pavement).difference(curb)
    cover_xy = (129.50,-159.28)
    cover = rotate(box(129.19,-159.54,129.81,-159.02), -13, origin=cover_xy).intersection(pavement)
    assert pit.area > 2.9 and cover.area > .30
    pavers = pavement.difference(unary_union([apron,curb,pit,cover]))
    slabs = stone_courses(pavers,edges)
    borders = []
    for geom, name in ((apron,'aggregate'),(pit,'aggregate'),(cover,'cover')):
        borders.extend(faces(geom,name,edges))
    for (x0,y0),(x1,y1) in zip(edges,edges[1:]):
        if x1-x0 < .00015:
            continue
        borders.extend(faces(curb.intersection(box(x0,-175,x1,-145)), 'kerb', edges))
        borders.append(['kerb',[(x0,y0,.018),(x1,y1,.018),
                                (x1,y1,grade(x1,y1,edges)),(x0,y0,grade(x0,y0,edges))]])
    path = LineString(ROUTE)
    path_samples = [[round(p.x,5),round(p.y,5)] for step in range(101)
                    if pavement.buffer(-.026).covers(p:=path.interpolate(step/100, normalized=True))]
    sample_region = pavers.buffer(-.04)
    surface_samples = [[x/10,y/10] for x in range(970,1482,13) for y in range(-1671,-1480,9)
                       if sample_region.covers(Point(x/10,y/10))]
    assert len(path_samples) >= 98 and len(surface_samples) > 220
    crossing = []
    for x in (143.55,143.99,144.46,144.91,145.34):
        y_edge = interpolate(edges,x)
        y_island = island.intersection(LineString(((x,-178),(x,-161)))).bounds[3]
        crossing.append({'paving': [x,y_edge+.048], 'asphalt':[[x,y] for y in (
            y_edge-.055, (y_edge+y_island)/2, y_island+.06)], 'island':[x,y_island-.28]})
    return {
        'planarPavingAreaM2': round(pavement.area,3),
        'centreRouteLengthM': round(path.length,3),
        'roadEdges': edges,
        'surfaceSamples':surface_samples,
        'routeSamples':path_samples,
        'crossingSamples':crossing,
        'surfaces':slabs,
        'borders':borders,
    }


def main():
    root = Path(__file__).resolve().parents[2]
    output = root / 'result/blender/clm-aldwych-walk322'
    raw = json.loads((output / 'registration.json').read_text())
    plan = build_plan(raw)
    (output / 'plan.json').write_text(json.dumps(plan, separators=(',',':'))+'\n')
    print({name: len(plan[name]) for name in ('surfaces','borders','surfaceSamples','routeSamples','crossingSamples')})


if __name__ == '__main__':
    main()

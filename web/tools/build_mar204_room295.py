"""Build the documented Marshall 2.04 lecture room as a selectable study."""

import hashlib
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v294.blend"
BASE_SHA = "62328d3476c4a3cb2a41bdc396ab834590afe50b1a4f06ead5170cb4f165a7d6"
OUT = NATIVE / "mar204-room295"
COLLECTION = "MAR204_ROOM295_study"
SCENE = "ROOM295_MAR204"
PREFIX = "MAR204_295_"
PLAN = "data/collections/interiors/images/4dff5cf94dd1_MAR.2.04.gif"
PHOTO = "data/collections/interiors/images/21c728dc0539_MAR.2.04.jpg"
ARCHITECT = "data/collections/mar-built-registration-2026/grafton-marshall-built-plans-2022.pdf"
SOURCE_URLS = (
    "https://www.lse.ac.uk/admin/timetables/confirmed_old/ttrooms/marshall_building/5.htm",
    "https://cdn.ca.emap.com/wp-content/uploads/sites/12/2022/04/grafton-architects-architectural-review.pdf",
    "https://www.lse.ac.uk/study-at-lse/Assets/PDF/Open-Day/Open-Day-July-2026-programme.pdf",
)
SCALE_X, SCALE_Y = .0293, .0275
CEILING = 3.93
ROOM_SCOPE = ("依据LSE同房号平面与室内实照重建立体教室。平面可辨90个座位，"
              "包含嵌套马蹄桌、中央六席和前侧两组，按建筑师二层图的比例尺估算平面尺寸。"
              "斜梁、玻璃窗带及木条天花依据照片，台阶、层高和局部材料为估算。"
              "素材拍摄日期未知，房间独立展示。")
# Room-side finished wall lines. Door openings terminate at measured plan pixels.
OUTLINE = [(166, 369), (186, 369), (186, 325), (516, 325), (516, 357),
           (554, 357), (554, 695), (521, 695), (521, 731), (420, 731),
           (407, 716), (190, 716), (190, 695), (166, 695), (166, 682),
           (166, 653), (166, 643), (121, 585), (121, 479),
           (166, 423), (166, 411), (166, 383)]
DOORS = ((14, 15), (20, 21))
REAR_X = 554
WINDOW_LIMITS = (366, 688)
VIEWS = (
    ("mar-204-default-interior", "MAR.2.04窗带与阶梯桌排", (139, 557, 1.63), (490, 516, 1.80), 68),
    ("mar-204-teaching-interior", "MAR.2.04教学端与声学天花", (545, 524, 2.12), (160, 524, 1.72), 71),
)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


def write(path, record):
    Path(path).write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n")


def xy(point):
    x, y = point[:2]
    return ((x - 322) * SCALE_X, (526 - y) * SCALE_Y)


def exterior_coords(poly):
    return [list(p) for p in list(poly.exterior.coords)[:-1]]


def room_views():
    def web_point(p):
        x, y = xy(p)
        return [x, p[2], -y]
    return [{"code": "MAR", "name": name, "label": label, "spaceId": "mar-204",
             "view": {"position": web_point(camera), "target": web_point(target), "fov": fov}}
            for name, label, camera, target, fov in VIEWS]


def prepare_layout():
    from shapely.geometry import Point, Polygon, box

    assert sha(BASE) == BASE_SHA
    OUT.mkdir(parents=True, exist_ok=True)
    room = Polygon([xy(p) for p in OUTLINE])
    assert room.is_valid
    tables, seats = [], []

    def table(name, outline, floor):
        ring = Polygon([xy(p) for p in outline])
        assert ring.is_valid and room.covers(ring), name
        tables.append({"name": name, "outline": exterior_coords(ring), "floor": floor})

    def seat(group, x, y, tx, ty, floor):
        pos, target = xy((x, y)), xy((tx, ty))
        assert room.covers(Point(pos)), (group, pos)
        seats.append({"group": group, "centre": pos, "target": target, "floor": floor})

    # Left/right in the photograph, top/bottom in the plan. The shallow skew of
    # each row and the three bends in each horseshoe follow the drawn desktops.
    for name, y, slope, floor, facing in (
        ("near_north_outer", 389, .075, .36, 1), ("near_north_inner", 430, .070, .18, 1),
        ("near_south_inner", 626, -.088, .18, -1), ("near_south_outer", 667, -.092, .36, -1),
    ):
        table(name, [(236, y), (259, y - 1), (350, y + slope * 113),
                     (350, y + slope * 113 + 12), (241, y + 12)], floor)
        for x in (253, 274, 295, 316, 337):
            seat(name, x, y + slope * (x - 236) + 6 - facing * 18,
                 x, y + slope * (x - 236) + 6, floor)

    table("front_north", [(227, 473), (267, 474), (327, 482), (332, 507),
                           (267, 484), (234, 487)], 0)
    table("front_south", [(233, 581), (268, 578), (331, 557), (326, 584),
                          (267, 599), (228, 594)], 0)
    for group, coords, target in (
        ("front_north", [(239, 462), (263, 461), (287, 463), (311, 465), (341, 492)], 480),
        ("front_south", [(239, 601), (263, 601), (287, 598), (311, 594), (341, 571)], 584),
    ):
        for x, y in coords:
            tx, ty = (321, y) if x > 330 else (x, target)
            seat(group, x, y, tx, ty, 0)

    table("outer_horseshoe", [(379, 400), (513, 419), (520, 432), (525, 515),
                              (525, 551), (520, 636), (515, 648), (379, 672),
                              (379, 657), (501, 635), (506, 627), (510, 550),
                              (510, 516), (506, 439), (501, 430), (379, 412)], .36)
    table("inner_horseshoe", [(379, 442), (476, 455), (482, 464), (488, 515),
                              (488, 551), (482, 598), (475, 607), (379, 623),
                              (379, 609), (462, 594), (468, 586), (474, 548),
                              (474, 517), (467, 475), (462, 469), (379, 455)], .18)
    for row, floor, xs, top, bottom, ys, side in (
        ("outer_horseshoe", .36, (389, 410, 431, 452, 474, 495, 514), 391, 665,
         (432, 451, 471, 491, 511, 531, 552, 573, 594, 615, 635), 530),
        ("inner_horseshoe", .18, (390, 411, 432, 453, 473), 432, 624,
         (470, 490, 511, 531, 550, 572, 592), 492),
    ):
        for x in xs:
            seat(row, x, top + .144 * (x - xs[0]), x, top + 18, floor)
            seat(row, x, bottom - .148 * (x - xs[0]), x, bottom - 18, floor)
        for y in ys:
            x = side + 5.0 * math.sin(math.pi * (y - ys[0]) / (ys[-1] - ys[0]))
            seat(row, x, y, x - 20, y, floor)

    table("centre_six", [(379, 501), (430, 508), (430, 555), (379, 562),
                          (379, 549), (417, 543), (417, 519), (379, 513)], 0)
    for x, y, tx, ty in ((391, 492, 391, 508), (416, 493, 416, 509),
                         (441, 518, 425, 518), (441, 543, 425, 543),
                         (391, 568, 391, 551), (417, 565, 417, 550)):
        seat("centre_six", x, y, tx, ty, 0)

    table("north_high_row", [(323, 351), (493, 374), (493, 389), (323, 365)], .36)
    for i, x in enumerate((337, 358, 379, 400, 420, 440, 461, 482)):
        seat("north_high_row", x, 348 + i * 2.6, x, 367 + i * 2.6, .36)
    table("south_short_row", [(428, 683), (517, 673), (517, 688), (428, 697)], .36)
    for i, x in enumerate((440, 461, 482, 503)):
        seat("south_short_row", x, 704 - i * 2.8, x, 686 - i * 2.8, .36)
    assert len(seats) == 90
    assert [row["group"] for row in seats].count("centre_six") == 6

    # Main seating field and stepped aisles use one set of clipped level
    # regions. Coordinates of the risers are inferred from desk edges and
    # the timber-faced tier visible in the photo, not supplied as survey levels.
    def region(points):
        return Polygon([xy(p) for p in points])

    base_zone = region([(40, 450), (361, 450), (460, 465), (469, 503), (469, 558),
                        (460, 597), (361, 610), (40, 610)])
    middle_zone = region([(40, 405), (361, 405), (498, 424), (506, 443), (510, 516),
                          (510, 552), (506, 627), (498, 641), (361, 659), (40, 659)])
    # Untiered teaching-side landings align with the two doors.
    front = box(*(*xy((60, 760)), *xy((215, 290))))
    base_zone = room.intersection(base_zone.union(front))
    middle_zone = room.intersection(middle_zone.union(front))
    zones = ((0, base_zone), (.18, middle_zone.difference(base_zone)),
             (.36, room.difference(middle_zone)))

    def polygons(geometry):
        if geometry.geom_type == "Polygon":
            return [geometry]
        return [item for item in geometry.geoms if item.geom_type == "Polygon"]

    terraces = [{"height": z, "outline": exterior_coords(part)}
                for z, zone in zones for part in polygons(zone) if part.area > 1e-6]
    assert math.isclose(sum(zone.area for _, zone in zones), room.area, abs_tol=1e-8)
    # Preserve chair positions from source. Validate the stair assignment
    # against the actual footprint of every caster before authoring furniture.
    def floor_at(point):
        return next((z for z, zone in reversed(zones) if zone.buffer(1e-7).covers(Point(point))), None)

    for row in seats:
        assert floor_at(row["centre"]) == row["floor"], ("tier", row, floor_at(row["centre"]))
    uv = {z: zone for z, zone in zones}
    risers = []
    for low, high in ((0, .18), (.18, .36)):
        boundary = uv[low].intersection(uv[high])
        lines = [boundary] if boundary.geom_type == "LineString" else list(getattr(boundary, "geoms", ()))
        for line in lines:
            if line.geom_type != "LineString":
                continue
            risers.extend({"a": a, "b": b, "low": low, "high": high}
                          for a, b in zip(line.coords, list(line.coords)[1:]) if math.dist(a, b) > .035)
    layout = {"areaM2": round(room.area, 3), "terraces": terraces, "risers": risers,
              "seats": seats, "tables": tables,
              "registration": {"architectFloor2PrintedScaleMetres": 5,
                               "architectScaleGraphicPixels": 90,
                               "roomPlanToArchitectPixelRatios": [.527, .495],
                               "scaleXMetresPerPixel": SCALE_X, "scaleYMetresPerPixel": SCALE_Y,
                               "matchingPlan": "Upper-right theatre in the architect's published second-floor plan: convex teaching wall, two split fronts, nested horseshoes, far six-seat table and two exterior columns."}}
    write(OUT / "layout.json", layout)


try:
    import bpy
except ModuleNotFoundError:
    if __name__ == "__main__":
        prepare_layout()
else:
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(ROOT / "web/tools"))
    from build_room_samples167 import RoomGeometry
    from integrate_exterior_round194 import object_fingerprint
    from refine_portsmouth_exterior207 import material_fingerprint

    def material(g, name, color, roughness, transmission=0):
        mat = bpy.data.materials.new(PREFIX + name)
        mat.diffuse_color = (*color, 1)
        mat.use_nodes = True
        shader = mat.node_tree.nodes["Principled BSDF"]
        shader.inputs["Base Color"].default_value = mat.diffuse_color
        shader.inputs["Roughness"].default_value = roughness
        if transmission:
            shader.inputs["Transmission Weight"].default_value = transmission
            mat["webOpacity"] = .24
        g.materials[name] = mat

    def wall_span(g, family, finish, a, b, bottom, top, depth):
        a, b = Vector(a), Vector(b)
        edge = b - a
        centre = (a + b) / 2
        g.box(family, finish, (*centre, (bottom + top) / 2),
              (edge.length, depth, top - bottom), math.atan2(edge.y, edge.x))

    def rear_panel(g, family, finish, ring, x, width):
        ring = list(ring)
        signed = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))
        if signed < 0:
            ring.reverse()
        count = len(ring)
        vertices = [(depth, y, z) for depth in (x - width / 2, x + width / 2) for y, z in ring]
        faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
        faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
        g.add(family, finish, vertices, faces)

    def mesh_tree(objects):
        vertices, faces = [], []
        for obj in objects:
            offset = len(vertices)
            vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
            faces.extend(tuple(offset + i for i in f.vertices) for f in obj.data.polygons)
        return BVHTree.FromPolygons(vertices, faces)

    def build_shell(g, layout):
        for part in layout["terraces"]:
            g.prism("carpet_decks", "charcoal_carpet", part["outline"], -.14, part["height"] + .14)
        for entry in layout["risers"]:
            wall_span(g, "oak_risers", "oak_edge", entry["a"], entry["b"],
                      entry["low"], entry["high"] - .006, .026)
        perimeter = [xy(p) for p in OUTLINE]
        for i, (a, b) in enumerate(zip(perimeter, perimeter[1:] + perimeter[:1])):
            if OUTLINE[i][0] == OUTLINE[(i + 1) % len(OUTLINE)][0] == REAR_X:
                continue
            if any(i == start for start, _ in DOORS):
                wall_span(g, "door_lintels", "plaster", a, b, 2.22, CEILING, .16)
                u = (Vector(b) - Vector(a)).normalized()
                for end, direction in ((Vector(a), u), (Vector(b), -u)):
                    wall_span(g, "door_frames", "aluminium", end, end + direction * .035, 0, 2.23, .14)
                wall_span(g, "door_frames", "aluminium", a, b, 2.18, 2.225, .14)
                hinge = b if i == DOORS[0][0] else a
                tip = (hinge[0] - math.dist(a, b), hinge[1])
                wall_span(g, "open_oak_door_leaves", "oak_edge", hinge, tip, .016, 2.171, .046)
                g.box("open_leaf_pull", "aluminium", (tip[0]+.10, tip[1]+.028, 1.04), (.12, .037, .031))
            else:
                wall_span(g, "room_walls", "plaster", a, b, -.14, CEILING, .16)

        # The window head rises to the centre beneath the two concrete
        # branches. All panes are real openings without a scenery backdrop.
        x, _ = xy((REAR_X, 526))
        _, ytop = xy((REAR_X, WINDOW_LIMITS[0]))
        _, ybottom = xy((REAR_X, WINDOW_LIMITS[1]))
        _, ywall_top = xy((REAR_X, 357))
        _, ywall_bottom = xy((REAR_X, 695))
        centre = (ytop + ybottom) / 2
        sill = 1.02
        edges = [ybottom + (ytop - ybottom) * i / 8 for i in range(9)]
        heights = [2.75 + .79 * (1 - abs(y - centre) / (ytop - centre)) for y in edges]
        rear_panel(g, "window_sill", "concrete",
                   [(ywall_bottom, -.14), (ywall_top, -.14), (ywall_top, sill), (ywall_bottom, sill)],
                   x, .20)
        for a, b in ((ywall_bottom, ybottom), (ytop, ywall_top)):
            rear_panel(g, "window_end_piers", "concrete", [(a, sill), (b, sill), (b, CEILING), (a, CEILING)], x, .22)
        for i, (a, b) in enumerate(zip(edges, edges[1:])):
            lo, hi = heights[i:i+2]
            rear_panel(g, "concrete_branch_heads", "concrete",
                       [(a, lo), (b, hi), (b, CEILING), (a, CEILING)], x, .62)
            rear_panel(g, "vision_glass", "glass",
                       [(a, sill), (b, sill), (b, hi), (a, lo)], x + .051, .015)
            g.box("window_mullions", "aluminium", (x, a, (sill + lo) / 2), (.15, .046, lo - sill))
            g.tube("sloped_window_head", "aluminium", (x, a, lo), (x, b, hi), .026)
        g.box("window_mullions", "aluminium", (x, ytop, (sill + heights[-1]) / 2),
              (.15, .046, heights[-1] - sill))
        g.box("window_sill_rail", "aluminium", (x, centre, sill), (.16, ytop-ybottom, .049))
        for y in (ybottom + .18, ytop - .18):
            g.box("rear_piers", "concrete", (x - .21, y, CEILING / 2), (.47, .36, CEILING))

        # Oak fins have a dark continuous acoustic backer. The strips stop
        # within the structural wall run and are independent of the glazing.
        for py in (325, 716):
            _, face_y = xy((322, py))
            start, end = ((190, 511) if py == 325 else (193, 405))
            inset = -.094 if py == 325 else .094
            y = face_y + inset
            wall_span(g, "acoustic_backing", "acoustic_dark", (xy((start, py))[0], y),
                      (xy((end, py))[0], y), 1.06, 2.58, .035)
            for px in range(start + 2, end - 1, 3):
                xx, _ = xy((px, py))
                g.box("wall_oak_fins", "oak_edge", (xx, y + inset * .29, 1.82), (.044, .049, 1.52))
        g.prism("continuous_ceiling", "acoustic_dark", perimeter, CEILING, .15)
        # Oak ceiling strips are clipped against the actual room footprint.
        xmin = min(p[0] for p in perimeter)
        xmax = max(p[0] for p in perimeter)
        for n in range(math.ceil((xmax - xmin) / .108)):
            x = xmin + (n + .5) * .108
            if min(abs(x - centre) for centre in (-3.4, -.65, 2.16, 4.73)) < .097:
                continue
            ys = sorted(a[1] + (x-a[0]) * (b[1]-a[1]) / (b[0]-a[0])
                        for a, b in zip(perimeter, perimeter[1:] + perimeter[:1])
                        if (a[0] <= x < b[0]) or (b[0] <= x < a[0]))
            for lo, hi in zip(ys[::2], ys[1::2]):
                if hi-lo > .15:
                    g.box("oak_ceiling_fins", "oak_edge", (x, (lo+hi)/2, CEILING-.043), (.049, hi-lo-.09, .086))
        for x in (-3.4, -.65, 2.16, 4.73):
            for y in (-3.0, 0, 3.0):
                g.box("slot_lamp_housing", "dark_metal", (x, y, CEILING-.052), (.16, .28, .11))
                g.box("slot_lamp_diffuser", "light", (x, y, CEILING-.115), (.10, .19, .02))
        for py in (325, 716):
            xx, yy = xy((365, py))
            yy -= math.copysign(.18, yy)
            wall_span(g, "concrete_side_beams", "concrete", (xx-4.7, yy), (xx+4.15, yy), 3.18, CEILING+.01, .37)

    def task_chair(g, row):
        x, y = row["centre"]
        tx, ty = row["target"]
        z = row["floor"]
        angle = math.atan2(ty-y, tx-x) + math.pi / 2
        c, s = math.cos(angle), math.sin(angle)

        def at(u, v, height):
            return (x + c*u - s*v, y + s*u + c*v, z + height)

        g.box("upholstered_seats", "chair_fabric", at(0, 0, .46), (.42, .39, .056), angle)
        g.box("mesh_back_inset", "chair_mesh", at(0, .213, .727), (.378, .022, .365), angle)
        for sign in (-1, 1):
            g.tube("chair_perimeter", "dark_metal", at(sign*.205, .188, .50),
                   at(sign*.205, .22, .923), .015)
            g.tube("chair_arm_posts", "dark_metal", at(sign*.232, .022, .449),
                   at(sign*.232, .022, .626), .014)
            g.box("chair_arms", "dark_metal", at(sign*.232, 0, .641), (.037, .27, .027), angle)
        for height in (.535, .923):
            g.tube("chair_perimeter", "dark_metal", at(-.205, .22, height), at(.205, .22, height), .015)
        g.tube("chair_centre_columns", "dark_metal", at(0, 0, .09), at(0, 0, .44), .026)
        feet = []
        for i in range(5):
            theta = math.tau * i / 5
            u, v = .208*math.cos(theta), .208*math.sin(theta)
            g.box("chair_legs", "dark_metal", at(u/2, v/2, .070),
                  (.218, .027, .041), angle + theta)
            p = at(u, v, .025)
            g.box("casters", "dark_metal", p, (.034, .025, .05), angle)
            feet.append([p[0], p[1], z])
        return feet

    def add_tables(g, layout, support_at):
        feet, caps = [], []
        for table in layout["tables"]:
            ring = [Vector(p) for p in table["outline"]]
            edges = list(zip(ring, ring[1:] + ring[:1]))
            if sum(a.cross(b) for a, b in edges) < 0:
                ring.reverse()
                edges = list(zip(ring, ring[1:] + ring[:1]))
            z = table["floor"]
            g.prism("oak_desktop_edge", "oak_edge", ring, z+.719, .040)
            g.prism("graphite_desktops", "desktop_graphite", ring, z+.759, .018)
            seats = [Vector(row["centre"]) for row in layout["seats"] if row["group"] == table["name"]]
            for a, b in edges:
                span = b - a
                if span.length < .70:
                    continue
                outward = Vector((span.y, -span.x)).normalized()
                centre = (a + b) / 2
                # The panel faces the teaching well, leaving room for knees
                # along the nearest line of chairs.
                chair_side = any((p-centre).dot(outward) > .04 and
                                 abs((p-centre).dot(span.normalized())) <= span.length/2 and
                                 (p-centre).dot(outward) < .65 for p in seats)
                if chair_side:
                    continue
                wall_span(g, "oak_modesty_panels", "desk_oak", a-outward*.019, b-outward*.019,
                          z+.14, z+.726, .033)
                for fraction in (.20, .80):
                    p = a.lerp(b, fraction) - outward * .044
                    floor = support_at(*p)
                    g.box("table_footplates", "dark_metal", (*p, floor+.012), (.059, .057, .024))
                    g.tube("table_legs", "dark_metal", (*p, floor+.017), (*p, z+.723), .021)
                    feet.append([*p, floor])
                    caps.append([*p, z+.719])
        return feet, caps

    def build():
        layout = read(OUT / "layout.json")
        scene = bpy.data.scenes.new(SCENE)
        collection = bpy.data.collections.new(COLLECTION)
        scene.collection.children.link(collection)
        collection["roomSample"] = True
        collection["roomCode"] = "MAR.2.04"
        g = RoomGeometry(collection, PREFIX)
        for name, color, roughness in (
            ("plaster", (.60, .57, .51), .83), ("concrete", (.48, .455, .406), .85),
            ("charcoal_carpet", (.128, .137, .137), .97), ("oak_edge", (.36, .245, .146), .76),
            ("desk_oak", (.58, .471, .323), .65), ("desktop_graphite", (.085, .104, .111), .58),
            ("dark_metal", (.029, .037, .041), .49), ("chair_fabric", (.047, .056, .062), .91),
            ("chair_mesh", (.067, .081, .087), .94), ("aluminium", (.40, .418, .405), .35),
            ("acoustic_dark", (.068, .068, .063), .93), ("teaching_board", (.70, .73, .71), .59),
            ("display_glass", (.022, .031, .046), .29),
        ):
            material(g, name, color, roughness)
        if g.materials["glass"].users == 0:
            bpy.data.materials.remove(g.materials["glass"])
        material(g, "glass", (.79, .84, .86), .15, .91)
        build_shell(g, layout)
        vertices, faces = g.batches[("carpet_decks", "charcoal_carpet")]
        floor = BVHTree.FromPolygons(vertices, faces)
        # Furniture feet need the same finished floor as later mesh verification.
        def support_at(x, y):
            hit = floor.ray_cast(Vector((x, y, .56)), Vector((0, 0, -1)), .60)[0]
            assert hit is not None, (x, y)
            return hit.z

        legs, caps = add_tables(g, layout, support_at)
        feet = [p for row in layout["seats"] for p in task_chair(g, row)]
        teacher = {"centre": xy((146, 479)), "target": xy((192, 471)), "floor": 0}
        feet.extend(task_chair(g, teacher))
        xx, yy = xy((183, 466))
        g.box("teaching_lectern", "desk_oak", (xx, yy, .52), (.62, .84, 1.04))
        g.box("lectern_top", "desktop_graphite", (xx, yy, 1.054), (.66, .88, .028))
        g.box("lectern_monitor", "display_glass", (xx+.06, yy, 1.28), (.057, .42, .29))
        g.tube("lectern_monitor_support", "dark_metal", (xx, yy, 1.055), (xx+.06, yy, 1.155), .026)
        for py in (461, 596):
            a, b = xy((127, py-22)), xy((127, py+22))
            wall_span(g, "teaching_whiteboards", "teaching_board", a, b, 1.13, 2.23, .046)
        x, y, z = 3.0, 1.32, 2.87
        g.tube("display_mounts", "dark_metal", (x, y, z+.25), (x, y, CEILING+.01), .026)
        g.box("suspended_teaching_displays", "display_glass", (x, y, z), (.081, .95, .54))
        x = 2.15
        g.box("projector_body", "dark_metal", (x, .12, 3.37), (.39, .46, .17))
        g.tube("projector_mount", "dark_metal", (x, .12, 3.41), (x, .12, CEILING+.01), .026)
        g.tube("projector_lens", "aluminium", (x+.16, .1, 3.38), (x+.21, .1, 3.38), .047)
        objects = g.finish()
        for obj in objects:
            obj["roomCode"] = "MAR.2.04"
        write(OUT / "support-points.json", {"casters": feet, "tableFeet": legs, "tableCaps": caps})
        return scene, collection, objects

    def verify_fit():
        layout = read(OUT / "layout.json")
        support = read(OUT / "support-points.json")
        objects = list(bpy.data.collections[COLLECTION].all_objects)
        assert all(obj.type == "MESH" for obj in objects)

        def tree(*families):
            return mesh_tree([obj for obj in objects if any(obj.name.startswith(PREFIX + name) for name in families)])

        floors = tree("carpet_decks")
        ceiling = tree("continuous_ceiling")
        caps = tree("oak_desktop_edge")
        structure = tree("room_walls", "door_lintels", "door_frames", "window_sill", "concrete_branch_heads",
                         "rear_piers", "window_end_piers", "window_mullions", "sloped_window_head")
        glazing = tree("vision_glass")
        occupancy = tree("room_walls", "door_frames", "oak_modesty_panels", "graphite_desktops",
                         "chair_", "upholstered_seats", "mesh_back_inset", "teaching_lectern")
        down, up = Vector((0, 0, -1)), Vector((0, 0, 1))
        contacts = {}
        for kind in ("casters", "tableFeet"):
            for x, y, z in support[kind]:
                hit = floors.ray_cast(Vector((x, y, z+.08)), down, .20)[0]
                assert hit is not None and abs(hit.z-z) < 1e-4, ("support", kind, x, y, z, hit)
            contacts[kind] = len(support[kind])
        for x, y, z in support["tableCaps"]:
            hit = caps.ray_cast(Vector((x, y, z-.05)), up, .09)[0]
            assert hit is not None and abs(hit.z-z) < 1e-4, ("underside", x, y, z, hit)
        # Sample both genuine door openings clear of the jambs.
        door_probes = 0
        for i, j in DOORS:
            a, b = Vector(xy(OUTLINE[i])), Vector(xy(OUTLINE[j]))
            tangent = (b-a).normalized()
            normal = Vector((-tangent.y, tangent.x))
            for f in (.2, .5, .8):
                p = a.lerp(b, f)
                for height in (.08, .80, 1.6, 2.05):
                    hit = occupancy.ray_cast(Vector((*(p-normal*.21), height)), Vector((*normal, 0)), .42)[0]
                    assert hit is None, ("door", i, f, height, hit)
                    door_probes += 1

        pane_probes = 0
        x, _ = xy((REAR_X, 526))
        a, b = [xy((REAR_X, py))[1] for py in WINDOW_LIMITS]
        for bay in range(8):
            y = a + (b-a)*(bay+.5)/8
            height = 2.75+.79*(1-abs((bay+.5)/4-1))
            for fraction in (.18, .50, .82):
                z = 1.02+(height-1.02)*fraction
                origin = Vector((x-.40, y, z))
                direction = Vector((1, 0, 0))
                assert glazing.ray_cast(origin, direction, .9)[0] is not None
                assert structure.ray_cast(origin, direction, .9)[0] is None, ("aperture", bay, z)
                pane_probes += 1

        def inside(point):
            x, y = point
            crossings = sum((a[1] > y) != (b[1] > y) and
                            x < a[0] + (b[0]-a[0]) * (y-a[1]) / (b[1]-a[1])
                            for a, b in zip(OUTLINE, OUTLINE[1:] + OUTLINE[:1]))
            return crossings % 2 == 1

        floor_probes = ceiling_probes = 0
        for px in range(126, 554, 8):
            for py in range(326, 730, 8):
                if not inside((px+.03, py+.03)):
                    continue
                x, y = xy((px+.03, py+.03))
                surface = floors.ray_cast(Vector((x, y, .7)), down, .85)[0]
                assert surface is not None, ("floor-gap", px, py)
                top = ceiling.ray_cast(Vector((x, y, 2.2)), up, 2.1)[0]
                assert top is not None and abs(top.z - CEILING) < .0001
                floor_probes += 1
                ceiling_probes += 1

        # The clear transverse connection between the 350px desk ends and
        # the 379px horseshoe ends is tested across its full sampled depth.
        route_probes = 0
        for px in (358, 364, 370):
            for py in range(405, 663, 7):
                x, y = xy((px, py))
                z = floors.ray_cast(Vector((x,y,.70)), down, .74)[0].z
                hit = occupancy.ray_cast(Vector((x,y,z+.041)), up, 2.05)[0]
                assert hit is None, ("cross-aisle", px, py, hit)
                route_probes += 1
        assert all(obj.name.startswith(PREFIX) for obj in objects)
        triangles = sum(len(p.vertices) - 2 for obj in objects for p in obj.data.polygons)
        assert triangles < 48000, triangles
        return {"studentSeats": len(layout["seats"]), "teacherSeats": 1, "estimatedAreaM2": layout["areaM2"],
                "meshTriangles": triangles, "contactSamples": contacts,
                "tableUndersideContacts": len(support["tableCaps"]), "doorClearanceRays": door_probes,
                "windowSightlines": pane_probes, "floorHeightSamples": floor_probes,
                "ceilingCoverageSamples": ceiling_probes, "crossAisleSamples": route_probes, "newImages": 0}

    def build_component():
        assert sha(BASE) == BASE_SHA
        scene, collection, objects = build()
        bpy.context.window.scene = scene
        bpy.context.view_layer.update()
        fit = verify_fit()
        component = OUT / "component.blend"
        fingerprint = {obj.name: object_fingerprint(obj) for obj in objects}
        materials = {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials}
        source_paths = [ROOT / name for name in (PLAN, PHOTO, ARCHITECT)] + [OUT / "layout.json", OUT / "support-points.json"]
        space = {"code": "MAR", "id": "mar-204", "label": "MAR.2.04阶梯教室",
                 "collection": COLLECTION, "gallery": VIEWS[0][0], "interiorView": room_views()[0]["view"],
                 "scope": ROOM_SCOPE, "interiorStudy": {"kind": "room-sample", "label": "MAR.2.04阶梯教室",
                                                       "scope": ROOM_SCOPE}}
        bpy.data.libraries.write(str(component), {scene, collection}, fake_user=True, compress=True)
        write(OUT / "audit.json", {"version": 295, "building": "MAR", "baselineSha256": BASE_SHA,
              "destinationCollection": COLLECTION, "targetCollection": COLLECTION,
              "collectionSpec": {"name": COLLECTION, "scene": SCENE, "kind": "independent-room"},
              "scope": ROOM_SCOPE, "sourceUrls": SOURCE_URLS, "space": space, "gallerySuggestions": room_views(),
              "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
              "sourceHashes": {str(p.relative_to(ROOT)): sha(p) for p in source_paths},
              "addedObjects": list(fingerprint), "archivedObjects": [], "changedObjects": [],
              "addedFingerprints": fingerprint, "newMaterialGraphs": materials, "fit": fit})
        print("MAR204_COMPONENT_READY", fit, flush=True)

    def review_views(scene):
        bpy.context.window.scene = scene
        world = bpy.data.worlds.new(PREFIX + "review_world")
        world.use_nodes = True
        background = world.node_tree.nodes["Background"]
        background.inputs[0].default_value = (.70, .78, .87, 1)
        background.inputs[1].default_value = .55
        scene.world = world
        for x, y, energy in ((-3.1, 0, 460), (.5, -2.0, 420), (.5, 2.0, 420), (5.9, 0, 600)):
            lamp = bpy.data.lights.new(PREFIX + "review_light", "AREA")
            lamp.energy, lamp.shape, lamp.size = energy, "DISK", 3.2
            obj = bpy.data.objects.new(lamp.name, lamp)
            obj.location = (x, y, 3.67)
            scene.collection.objects.link(obj)
        camera = bpy.data.cameras.new(PREFIX + "review_camera")
        camera.sensor_fit = "VERTICAL"
        obj = bpy.data.objects.new(camera.name, camera)
        scene.collection.objects.link(obj)
        scene.camera = obj
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 12
        scene.cycles.use_denoising = True
        scene.render.resolution_x, scene.render.resolution_y = 1080, 810
        scene.render.resolution_percentage = 100
        scene.render.image_settings.file_format = "PNG"
        scene.view_settings.view_transform = "AgX"
        paths = {}
        for name, _, camera_point, target, fov in VIEWS:
            obj.location = (*xy(camera_point), camera_point[2])
            obj.rotation_euler = (Vector((*xy(target), target[2])) - obj.location).to_track_quat("-Z", "Y").to_euler()
            camera.angle_y = math.radians(fov)
            path = OUT / (name + ".png")
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True)
            paths[str(path.relative_to(ROOT))] = sha(path)
        return paths

    def verify_component():
        audit = read(OUT / "audit.json")
        path = ROOT / audit["componentPath"]
        assert sha(path) == audit["componentSha256"] and sha(BASE) == BASE_SHA
        bpy.ops.wm.open_mainfile(filepath=str(path))
        scene = bpy.data.scenes[SCENE]
        bpy.context.window.scene = scene
        bpy.context.view_layer.update()
        assert set(bpy.data.objects) == set(scene.objects)
        assert {obj.name: object_fingerprint(obj) for obj in scene.objects} == audit["addedFingerprints"]
        assert {mat.name: material_fingerprint(mat) for obj in scene.objects
                for mat in obj.data.materials} == audit["newMaterialGraphs"]
        assert not any(image.source == "FILE" for image in bpy.data.images)
        fit = verify_fit()
        assert fit == audit["fit"]
        views = review_views(scene)
        assert sha(path) == audit["componentSha256"] and sha(BASE) == BASE_SHA
        record = {"status": "passed-independent-native-room", "freshBlenderProcess": True,
                  "baselineSha256": BASE_SHA, "componentSha256": sha(path), "fit": fit, "views": views}
        write(OUT / "fresh-process-verification.json", record)


if __name__ == "__main__" and "bpy" in globals():
    build_component()

"""Author source terraces, roofhouse glass, supported PV and rooflight caps.

Every finish has one owner. A source screen wall may stand above an open
terrace; it does not imply an opaque roof or a place for an old PV module.
"""
from itertools import pairwise

import numpy as np
import saw_envelope_geometry270 as geometry
import shapely
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.geometry.polygon import orient


def bind(row, source, name=None, public=False):
    row.update(name=name or "SAW270_Rebuilt_"+source["name"], originalObject=source["name"], sourceObject=source["name"],
        retainedSourceName=source["name"], destinationCollection=source["owners"][0] if public else "SAW_EXTERIOR", worldMatrix=np.eye(4).tolist())
    return row


def set_slot(record, slot):
    record["materialIndices"] = [slot]*len(record["polygons"])
    return record


def solid_finish(name, cap, top_parts, top_z, thickness, bottom_material, materials):
    parts = []
    for polygon, slot in top_parts:
        part = geometry.surface_mesh(name, polygon, lambda _x, _y: top_z, materials[slot])
        parts.append(set_slot(part, slot))
    bottom = geometry.surface_mesh(name, cap, lambda _x, _y: top_z-thickness, bottom_material)
    bottom["polygons"] = [face[::-1] for face in bottom["polygons"]]
    parts.append(set_slot(bottom, materials.index(bottom_material)))
    sides = {"vertices": [], "polygons": [], "materialIndices": []}
    for polygon in geometry.polygons(cap):
        polygon = orient(polygon, sign=1.)
        for ring in [polygon.exterior, *polygon.interiors]:
            points = list(ring.coords)
            for a, b in pairwise(points):
                start = len(sides["vertices"])
                sides["vertices"].extend([[*a, top_z-thickness], [*b, top_z-thickness], [*b, top_z], [*a, top_z]])
                face = [start, start+1, start+2, start+3]
                sides["polygons"].append(face)
                sides["materialIndices"].append(materials.index(bottom_material))
    parts.append(sides)
    return geometry.clean_mesh(geometry.merge_meshes(name, parts, materials))


def curtain(envelope, band, name, materials, columns=None, family="rear"):
    low, high = geometry.BAND_RANGES[band]
    if band == 2:
        high = 21.72
    if family == "notch":
        low, high = geometry.BAND_RANGES[band]
    if columns is None:
        interval = envelope.glass_interval(band, low)
        row = envelope.rows(band, low)[0]["families"][family]
        length = row["length"]*(interval[1]-interval[0])
        columns = np.linspace(0, 1, max(2, int(np.ceil(length/1.10))+1))
    if band == 3 and envelope.folded_roof is not None:
        interval = [0., 1.] if family == "notch" else envelope.glass_interval(band, 21.9)
        extra = [(t-interval[0])/(interval[1]-interval[0]) for t in envelope.knots(family, band)]
        columns = sorted({*columns, *[t for t in extra if 0. < t < 1.]})
    vertices, faces, posts, crossbars = [], [], [], []
    def t_value(fraction, z):
        if family == "notch":
            return fraction
        interval = envelope.glass_interval(band, z)
        return interval[0]+(interval[1]-interval[0])*fraction
    def head(fraction):
        t = t_value(fraction, 21.9)
        return envelope.roof_height(family, t, -.17) if band == 3 else high
    stations = sorted({low, *[z for z in [3.45, 7.8, 8.1, 11.1, 14.1, 18., 21.9] if low < z < high], high})
    for a, b in pairwise(columns):
        for za, zb in pairwise(stations):
            top_a = min(zb, head(a))
            top_b = min(zb, head(b))
            if min(top_a, top_b) <= za+.08:
                continue
            bottom = za+.04 if abs(za-low) < 1e-6 else za
            upper_a = top_a-.08 if band == 3 and top_a < high else top_a-.08 if abs(top_a-high) < 1e-6 else top_a
            upper_b = top_b-.08 if band == 3 and top_b < high else top_b-.08 if abs(top_b-high) < 1e-6 else top_b
            points = [envelope.point(family, t_value(a, bottom), bottom, -.17, band),
                envelope.point(family, t_value(b, bottom), bottom, -.17, band),
                envelope.point(family, t_value(b, upper_b), upper_b, -.17, band),
                envelope.point(family, t_value(a, upper_a), upper_a, -.17, band)]
            start = len(vertices)
            vertices.extend(point.tolist() for point in points)
            faces.append([start, start+1, start+2, start+3])
    for fraction in columns:
        end = min(high, head(fraction))
        z_stations = sorted({low, end, *[z for z in stations if low < z < end]})
        for za, zb in pairwise(z_stations):
            a = envelope.point(family, t_value(fraction, za), za, -.17, band)
            b = envelope.point(family, t_value(fraction, zb), zb, -.17, band)
            if np.linalg.norm(b-a) > .01:
                posts.append(geometry.beam_mesh(name, a, b, .06, .08, materials[1]))
    cross_z = [low, high] if family == "rear" else [z for z in [0., 3.45, 8.1, 11.1, 14.1, 18., 21.9] if low <= z <= high]
    if band == 2 and family == "rear":
        cross_z += [19.3, 20.6]
    for datum in sorted(set(cross_z)):
        for a, b in pairwise(columns):
            za = min(datum, head(a))-.04 if datum == high else datum
            zb = min(datum, head(b))-.04 if datum == high else datum
            pa = envelope.point(family, t_value(a, za), za, -.17, band)
            pb = envelope.point(family, t_value(b, zb), zb, -.17, band)
            if min(za, zb) >= low-.01 and np.linalg.norm(pb-pa) > .01:
                crossbars.append(geometry.beam_mesh(name, pa, pb, .08, .08, materials[1]))
    pane = {"name": name, "vertices": vertices, "polygons": faces, "materials": [materials[0]], "materialIndices": [0]*len(faces)}
    return pane, geometry.merge_meshes(name, posts, [materials[1]]), geometry.merge_meshes(name, crossbars, [materials[1]])



def domain_head(envelope, family, band, u):
    domain = envelope.domain(family, band)
    section = domain.intersection(LineString([[u, -1], [u, 40]]))
    return section.bounds[3] if not section.is_empty else -1.


def edge_assemblies(objects, envelope, towers):
    records, support = [], []
    metal = objects["SAW_D5_roof83_pv_frames"]["materials"][0]
    brick = objects["SAW_SAW_rear_6_pierced_wall"]["materials"][0]
    parapets, coping = [], []
    for floor, band, family_name in [(18., 1, "green"), (21.9, 2, "upper")]:
        posts, rails = [], []
        rail_material = objects[f"SAW_D5_roof83_{family_name}_rail_top"]["materials"][0]
        for family in geometry.FAMILIES:
            length = envelope.lengths[family]
            for a, b, _ in geometry.cap_bearing_ranges(envelope, family, band, 0., length):
                # Only exposed perimeter edges get a guard. The large source
                # triangular end screens already close the higher segment.
                stations = np.linspace(a, b, max(2, int(np.ceil((b-a)/.25))+1))
                needed = []
                for u in stations:
                    xy = envelope.point(family, u/length, floor, -.115, band)[:2]
                    tower = any(polygon.buffer(.045).covers(Point(xy)) for polygon in towers)
                    top = domain_head(envelope, family, 2, u) if floor == 18. and family == "north" else envelope.roof_height(family, u/length) if floor == 21.9 and family == "north" else floor+.30 if floor == 18. else floor
                    needed.append(not tower and top < floor+1.02)
                for i in range(len(stations)-1):
                    if not (needed[i] and needed[i+1]):
                        continue
                    pa = envelope.point(family, stations[i]/length, floor+1.05, -.115, band)
                    pb = envelope.point(family, stations[i+1]/length, floor+1.05, -.115, band)
                    rails.append(geometry.beam_mesh("guard-top", pa, pb, .05, .05, rail_material))
                for u in np.linspace(a, b, max(2, int(np.ceil((b-a)/1.05))+1)):
                    xy = envelope.point(family, u/length, floor, -.115, band)[:2]
                    if any(polygon.buffer(.045).covers(Point(xy)) for polygon in towers):
                        continue
                    top = domain_head(envelope, family, 2, u) if floor == 18. and family == "north" else envelope.roof_height(family, u/length) if floor == 21.9 and family == "north" else floor+.30 if floor == 18. else floor
                    if top >= floor+1.02:
                        continue
                    base = envelope.point(family, u/length, floor, -.115, band)
                    high = base+np.array([0., 0., 1.05])
                    posts.append(geometry.beam_mesh("guard-post", base, high, .018, .018, rail_material))
                    support.append({"floor": floor, "family": family, "u": float(u), "footXY": base[:2].tolist(), "baseZ": floor})
                if floor == 18. and family != "north":
                    part = geometry.wall_mesh("T01-parapet", family, band, shapely.geometry.box(a, 18., b, 18.3), envelope, [brick])
                    if part:
                        parapets.append(part)
                    for ua, ub in pairwise(stations):
                        pa = envelope.point(family, ua/length, 18.315, -.115, band)
                        pb = envelope.point(family, ub/length, 18.315, -.115, band)
                        coping.append(geometry.beam_mesh("T01-coping", pa, pb, .27, .03, metal))
        records.append(bind(geometry.merge_meshes("posts", posts, [rail_material]), objects[f"SAW_D5_roof83_{family_name}_rail_pickets"]))
        records.append(bind(geometry.merge_meshes("rails", rails, [rail_material]), objects[f"SAW_D5_roof83_{family_name}_rail_top"]))
    if parapets:
        records.append(bind(geometry.merge_meshes("parapets", parapets, [brick]), objects["SAW_SAW_rear_6_pierced_wall"], "SAW270_Source_T01_brick_parapets"))
    # Metal caps follow the two triangular end-wall tops, with no opaque cover
    # across the terrace itself. The upper field remains truly open.
    length = envelope.lengths["north"]
    middle_start = envelope.profiles["sixth-full-slab"]["families"]["north"]["t"][0]
    main_start = envelope.profiles["sixth-occupied"]["families"]["north"]["t"][0]
    for band, ta, tb in [(2, 0., middle_start), (3, middle_start, main_start)]:
        stations = np.linspace(ta, tb, max(2, int((tb-ta)*length/.25)+1))
        for a, b in pairwise(stations):
            za = domain_head(envelope, "north", band, a*length) if band == 2 else envelope.roof_height("north", a)
            zb = domain_head(envelope, "north", band, b*length) if band == 2 else envelope.roof_height("north", b)
            pa = envelope.point("north", a, za+.015, -.115, band)
            pb = envelope.point("north", b, zb+.015, -.115, band)
            if np.linalg.norm(pb-pa) > .01:
                coping.append(geometry.beam_mesh("screen-coping", pa, pb, .27, .03, metal))
    if envelope.folded_roof is not None:
        # Continuous estimated metal edge flashing, split at every true fold.
        # The original material and object identity are reused.
        main = shape(envelope.plan["roofCaps"]["mainRoom"])
        for tower in towers:
            main = main.difference(tower)
        for facet in envelope.folded_roof.facets(main):
            edge = facet["polygon"].boundary.intersection(main.boundary)
            lines = [edge] if edge.geom_type == "LineString" else list(getattr(edge, "geoms", []))
            normal = np.r_[-np.asarray(facet["gradient"]), 1.]
            normal /= np.linalg.norm(normal)
            for line in lines:
                if line.geom_type != "LineString":
                    continue
                for a, b in pairwise(np.asarray(line.coords)):
                    if np.linalg.norm(b-a) < .01:
                        continue
                    pa = np.r_[a, envelope.roof_top(a)]+normal*.015
                    pb = np.r_[b, envelope.roof_top(b)]+normal*.015
                    coping.append(geometry.beam_mesh("roof-edge-flashing", pa, pb, .18, .03, metal, normal))
    records.append(bind(geometry.merge_meshes("coping", coping, [metal]), objects["SAW_roof_edge_coping"]))
    return records, support


def prepare(objects, envelope):
    plan = envelope.plan
    caps = {key: shape(value) for key, value in plan["roofCaps"].items()}
    output, proof = [], {}
    green, cap1 = caps["T01Planting"], caps["T01Structure"]
    metal = objects["SAW_D5_roof83_green_roof_fascia"]["materials"][0]
    sedum = objects["SAW_D5_roof83_green_roof"]["materials"][0]
    row = solid_finish("T01", cap1, [(green, 0), (cap1.difference(green), 1)], 18., .18, metal, [sedum, metal])
    output.append(bind(row, objects["SAW_D5_roof83_green_roof"]))
    # The lower rooflight cap closes the lower source void at the retained
    # estimated7.8m curtain head. Frames are estimated, not a recovered schedule.
    low_cap = caps["lowRooflights"]
    low_glass = objects["SAW206_lower_roof_clear_glazing"]["materials"][0]
    low = geometry.surface_mesh("lower-rooflights", low_cap, lambda _x, _y: 7.8, low_glass, bottom=lambda _x, _y: 7.78)
    output.append(bind(geometry.clean_mesh(low), objects["SAW206_lower_roof_clear_glazing"], "SAW270_Source_lower_rooflight_cap"))
    rafters = []
    # The source plan labels rooflights. The1.2m regular frame pitch is a model
    # estimate; it does not assert a recovered manufacturer framing schedule.
    direction = np.asarray(envelope.profiles["ground-retained"]["families"]["rear"]["xy"])[2]
    origin = np.asarray(low_cap.centroid.coords[0])
    axis = direction-origin
    axis /= np.linalg.norm(axis)
    cross = np.array([-axis[1], axis[0]])
    for first, second in [(axis, cross), (cross, axis)]:
        bounds = np.vstack([np.asarray(part.exterior.coords) for part in geometry.polygons(low_cap)]) @ first
        for station in np.arange(np.floor(bounds.min()/1.2)*1.2, bounds.max()+1.2, 1.2):
            centre = first*station
            line = low_cap.intersection(LineString([centre-second*100, centre+second*100]))
            segments = [line] if line.geom_type == "LineString" else list(getattr(line, "geoms", []))
            for segment in segments:
                if segment.geom_type != "LineString" or segment.length < .08:
                    continue
                a, b = np.asarray(segment.coords)[[0, -1]]
                rafters.append(geometry.beam_mesh("rooflight-rafter", [*a, 7.74], [*b, 7.74], .04, .08, metal))
    output.append(bind(geometry.merge_meshes("rooflight-frames", rafters, [metal]),
        objects["SAW_D5_roof83_lower_mullions"], "SAW270_Source_lower_rooflight_grid"))
    # The main roof has a real underside; all PV feet reach its actual top.
    main = caps["mainRoom"]
    towers = [Polygon(row["xy"]) for row in plan["opaqueProjections"]]
    for tower in towers:
        main = main.difference(tower)
    gradient, offset = envelope.gradient, envelope.roof_offset
    roof_material = objects["SAW_D5_roof83_metal_fields"]["materials"][0]
    roof = envelope.folded_roof.mesh("main-roof", main, roof_material, geometry) if envelope.folded_roof is not None else geometry.surface_mesh(
        "main-roof", main, lambda x, y: gradient @ [x, y]+offset, roof_material,
        bottom=lambda x, y: gradient @ [x, y]+offset-.15)
    output.append(bind(geometry.clean_mesh(roof), objects["SAW_D5_roof83_metal_fields"]))
    # Source opaque projections remain unclassified. The top is constrained by
    # section043 chimney level; the model does not identify a lift overrun.
    masses, caps_top = [], []
    brick = objects["SAW_D5_roof83_chimneys"]["materials"][0]
    for tower in towers:
        masses.append(geometry.surface_mesh("opaque-projection", tower, lambda _x, _y: 28.9, brick, bottom=lambda _x, _y: 0.))
        caps_top.append(geometry.surface_mesh("opaque-cap", tower.buffer(.05, join_style=2), lambda _x, _y: 28.98, metal, bottom=lambda _x, _y: 28.9))
    output.append(bind(geometry.clean_mesh(geometry.merge_meshes("opaque-projections", masses, [brick])), objects["SAW_D5_roof83_chimneys"]))
    output.append(bind(geometry.clean_mesh(geometry.merge_meshes("opaque-caps", caps_top, [metal])), objects["SAW_D5_roof83_flue_capping"]))
    # Two distinct source roofhouse curtains, with pane heads below real slab
    # soffits. Their old estimated geometries are not carried into source voids.
    for family, band in [("lower", 2), ("upper", 3)]:
        glass_obj = objects[f"SAW206_{family}_roof_clear_glazing"]
        timber = objects[f"SAW_D5_roof83_{family}_mullions"]["materials"][0]
        pane, posts, beams = curtain(envelope, band, family, [glass_obj["materials"][0], timber])
        output.append(bind(pane, glass_obj))
        output.append(bind(posts, objects[f"SAW_D5_roof83_{family}_mullions"]))
        target = objects["SAW_D5_roof83_lower_transoms"] if family == "lower" else objects["SAW_D5_roof83_upper_mullions"]
        output.append(bind(beams, target, "SAW270_Source_"+family+"_roof_base_and_head_transoms"))
    # Complete the distinct full-height clear notch and its frame columns.
    facade = next(row for row in geometry.read("result/blender/stage82/saw-curtain-audit.json")["facades"] if row["family"] == "glazed_notch_return")
    columns = np.asarray(facade["columns"])/facade["length"]
    notch_glass = objects["SAW206_glazed_notch_return_clear_glazing"]
    notch_timber = objects["SAW_D5_curtain82_glazed_notch_return_mullions"]
    panes, posts, beams = [], [], []
    for band in range(4):
        pane, frame, bars = curtain(envelope, band, "notch", [notch_glass["materials"][0], notch_timber["materials"][0]], columns, "notch")
        panes.append(pane)
        posts.append(frame)
        beams.append(bars)
    output.append(bind(geometry.merge_meshes("notch-glass", panes, notch_glass["materials"]), notch_glass))
    output.append(bind(geometry.merge_meshes("notch-posts", posts, notch_timber["materials"]), notch_timber))
    output.append(bind(geometry.merge_meshes("notch-bars", beams, objects["SAW_D5_curtain82_glazed_notch_return_transoms"]["materials"]), objects["SAW_D5_curtain82_glazed_notch_return_transoms"]))
    # PV sheets/frames retain the1x1.6m form and source palette. Their quantity
    # remains an estimate constrained by the new supported roof, not old voids.
    panels, frame_parts, feet = [], [], []
    frame_material = objects["SAW_D5_roof83_pv_frames"]["materials"][0]
    sheet_material = objects["SAW_D5_roof83_pv_modules"]["materials"][0]
    for index, panel in enumerate(plan["pv"]["panels"]):
        centre, x_axis, y_axis, normal = [np.asarray(panel[key]) for key in ["centre", "xAxis", "yAxis", "normal"]]
        corners = np.asarray(panel["corners"])
        polygon = Polygon(corners[:, :2])
        if not main.buffer(-.20).covers(polygon):
            continue
        panels.append({"vertices": corners.tolist(), "polygons": [[0, 1, 2, 3]], "materialIndices": [0]})
        for a, b in zip(corners, np.roll(corners, -1, axis=0)):
            frame_parts.append(geometry.beam_mesh("pv-frame", a, b, .025, .045, frame_material, normal))
        for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
            top = centre+x_axis*sx*.485+y_axis*sy*.785-normal*.0225
            panel_gradient = np.asarray(panel.get("roofGradient", gradient))
            panel_offset = panel.get("roofOffset", offset)
            distance = float((top[2]-panel_gradient @ top[:2]-panel_offset)/(normal[2]-panel_gradient @ normal[:2]))
            base = top-normal*distance
            feet.append(geometry.beam_mesh("pv-foot", base, top, .04, .04, frame_material))
    sheets = geometry.merge_meshes("PV-sheets", panels, [sheet_material])
    sheets["uvMode"] = "pv-unit-quad"
    output.append(bind(sheets, objects["SAW_D5_roof83_pv_modules"]))
    output.append(bind(geometry.merge_meshes("PV-frames", frame_parts, [frame_material]), objects["SAW_D5_roof83_pv_frames"]))
    output.append(bind(geometry.merge_meshes("PV-feet", feet, [frame_material]), objects["SAW_D5_roof83_pv_frames"], "SAW270_Source_supported_PV_feet"))
    edges, guard_support = edge_assemblies(objects, envelope, towers)
    output.extend(edges)
    proof["guardFootStations"] = guard_support
    proof.update(mainRoofArea=main.area, T01PlantingArea=green.area, T01StructureArea=cap1.area,
        T02StructureArea=caps["T02Structure"].area, estimatedPVCount=len(panels), estimatedPVArea=len(panels)*1.6,
        oldEstimatedPVCount=159, oldPVPositionListReused=False, supportedPVFeet=len(feet),
        quantityStatus="Model estimate; retained budget159is not an as-built constraint",
        roofTopMinimum=min(vertex[2] for vertex in roof["vertices"])+.15,
        roofTopMaximum=max(vertex[2] for vertex in roof["vertices"]),
        roofTopology="source-constrained-estimated-folds" if envelope.folded_roof is not None else "estimated-single-plane")
    return output, proof

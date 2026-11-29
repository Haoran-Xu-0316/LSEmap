"""Prepare the complete source-controlled SAW270 mass, roofs and PV study.

Historical CAD controls determine XY. Existing level datums remain estimates.
The public floor outlines are not treated as a lower-atrium enclosure: the
retained geographic rear at ground-to7.8m encloses the documented rooflight void,
then the upper active-wall outlines define the successive setbacks.
"""
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from shapely import affinity, set_precision
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw270/complete"
# Original roof-plan figure031, enlarged grid. Outer grey parapet and dotted
# planting hatch are separately traced from the enlarged original raster.
T01_PARAPET_CAD = [[188, 688], [343, 688], [343, 1416], [184, 1378], [266, 1040]]
T01_PLANTING_CAD = [[199, 700], [334, 700], [334, 1403], [196, 1367], [278, 1040]]
T02_OUTER_CAD = [[340, 677], [600, 720], [480, 1085], [600, 1500], [340, 1443]]
T02_TIMBER_CAD = [[364.89, 1391.76], [585.18, 1448.57], [480, 1085], [598.10, 719.05], [581.53, 765.24], [364.80, 730.93]]
OPAQUE_T02_CAD = [[340, 1390], [420, 1410], [410, 1465], [340, 1443]]
OPAQUE_ST02_CAD = [[1510, 1640], [1604, 1640], [1604, 1515]]
# Indices refer to the frozen public contour, clockwise from its rear path.
# They identify wall corners; intervening notches are retained, not simplified.
TAGS = {3.45: [4, 6, 8, 9, 10], 8.1: [5, 8, 10, 12, 13], 11.1: [5, 8, 10, 12, 13],
    14.1: [5, 8, 10, 12, 13], 18.: [6, 8, 10, 12, 13], 21.9: [8, 9, 11, 13, 14]}
FAMILIES = ["rear", "north", "central", "notch", "return", "south"]


def helper():
    spec = importlib.util.spec_from_file_location("saw270_mass_source_audit", ROOT/"web/tests/audit_saw_stairs270.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def cad_world(module, points, level, common):
    pixels = module.candidate_to_cad([[0, 0], [1, 0], [0, 1]], level, common)
    basis, offset = (pixels[1:]-pixels[0]).T, pixels[0]
    return (np.asarray(points)-offset) @ np.linalg.inv(basis).T


def cyclic(points, start, stop):
    return np.asarray([points[i%len(points)] for i in range(start, stop+1)])


def tagged(points, tags):
    points = np.asarray(points)
    if np.linalg.norm(points[0]-points[-1]) < 1e-6:
        points = points[:-1]
    n, c, v, s, e = tags
    notch = points[v:s+1]
    return {"rear": cyclic(points, e, n+len(points)), "north": points[n:c+1], "central": points[c:v+1],
        "notch": notch[:2] if len(notch) > 2 else notch, "return": notch[1:] if len(notch) > 2 else np.array([notch[-1], notch[-1]]), "south": points[s:e+1]}


def ring_from_families(families):
    ring = []
    for family in FAMILIES:
        path = np.asarray(families[family])
        ring.extend(path[:-1])
    return np.asarray(ring)


def miter_vectors(ring):
    out = []
    for index, point in enumerate(ring):
        a = point-ring[index-1]
        b = ring[(index+1)%len(ring)]-point
        a /= np.linalg.norm(a)
        b /= np.linalg.norm(b)
        na, nb = np.array([-a[1], a[0]]), np.array([-b[1], b[0]])
        direction = na+nb
        direction /= np.linalg.norm(direction)
        out.append(direction/max(.20, direction @ na))
    return np.asarray(out)


def profile_record(name, families, datum):
    clean = {}
    n0 = np.array([-55.152458918813714, 37.027000102996226])
    nu = np.array([.28151512146, -.959556818])
    nn = np.array([.959556818, .28151512146])
    for key, path0 in list(families.items()):
        path0 = np.asarray(path0)
        if key != "north" or len(path0) < 3 or name == "sixth-full-slab":
            continue
        prefix = []
        active = path0
        if name == "fifth-outer-and-T01":
            prefix, active = [path0[0]], path0[1:]
        q = (active-n0) @ nu
        depth = (active-n0) @ nn
        assert np.all(np.diff(q) > 0), name
        sampler = PchipInterpolator(q, depth)
        stations = np.unique(np.r_[q, np.arange(q[0], q[-1], .25)])
        curve = n0+stations[:, None]*nu+sampler(stations)[:, None]*nn
        families[key] = np.vstack([*prefix, *curve])
    for family, path in families.items():
        path = np.asarray(path)
        clean[family] = [path[0]]
        clean[family].extend(point for point in path[1:] if np.linalg.norm(point-clean[family][-1]) > 1e-7)
        if len(clean[family]) == 1:
            clean[family].append(clean[family][0])
    ring = ring_from_families(clean)
    ring = np.array([p for i, p in enumerate(ring) if i == 0 or np.linalg.norm(p-ring[i-1]) > 1e-7])
    polygon = Polygon(ring)
    assert polygon.is_valid, (name, polygon.wkt)
    assert not polygon.exterior.is_ccw, name
    miters = miter_vectors(ring)
    data = {}
    for family, path in clean.items():
        path = np.asarray(path)
        length = np.linalg.norm(np.diff(path, axis=0), axis=1)
        distance = np.r_[0, np.cumsum(length)]
        t = distance/distance[-1] if distance[-1] > 1e-8 else np.array([0., 1.])
        normals = [miters[int(np.argmin(np.linalg.norm(ring-p, axis=1)))] for p in path]
        if family == "north":
            t = ((path-n0) @ nu+.30)/(18.88788917488956+.30)
            if name not in ("fifth-occupied", "sixth-full-slab", "sixth-occupied"):
                t[0] = 0.
            t[-1] = 1.
            assert np.all(np.diff(t) > 0), name
        if family == "rear" and name in ("ground-retained", "first-atrium-enclosure", "low-roof-enclosure"):
            old_path = np.array([[-59.387542872961305,-14.040426550887354],[-65.35756368530886,-16.232138026004037],[-67.30122764274125,-12.048807727307583],[-80.26812065693328,18.413851828796144],[-84.5926978307254,28.560662182775076],[-76.99138384739693,31.853781592531735],[-76.14454075413661,28.171125148305727],[-65.03764380659558,30.2181201989209],[-55.152458918813714,37.027000102996226]])
            distance0 = np.r_[0, np.cumsum(np.linalg.norm(np.diff(old_path, axis=0), axis=1))]
            t = distance0/distance0[-1]
        data[family] = {"xy": path.tolist(), "t": t.tolist(), "normals": np.asarray(normals).tolist(), "length": float(distance[-1])}
    return {"name": name, "datum": datum, "families": data, "polygon": polygon.__geo_interface__, "area": polygon.area}


def roof_plane(polygon, upper_glass):
    axis = upper_glass[-1]-upper_glass[0]
    axis /= np.linalg.norm(axis)
    across = np.array([axis[1], -axis[0]])
    points = np.asarray(polygon.exterior.coords[:-1])
    if (points.mean(axis=0)-upper_glass.mean(axis=0)) @ across < 0:
        across = -across
    distance = points @ across
    slope = 1.5/(distance.max()-distance.min())
    gradient = across*slope
    offset = 26.4-distance.min()*slope
    return {"gradient": gradient.tolist(), "offset": float(offset), "minimum": 26.4, "maximum": 27.9,
        "status": "Estimated single drainage plane within source roofFFL26.4varies/apex27.9; photograph supports one coherent upper PV field, not a surveyed pitch"}


def pv_layout(polygon, plane, angle):
    # Actual frame footprint, not just the dark sheet, must fit the supported
    # upper roof.159 is an upper modelling budget, never an as-built inventory.
    local = affinity.rotate(polygon, -angle, origin=(0, 0)).buffer(-.25)
    minx, miny, maxx, maxy = local.bounds
    best = []
    chosen = None
    for ox in (0., .275, .55, .825):
        for oy in (0., .43, .86, 1.29):
            cells = []
            for y in np.arange(miny+oy, maxy-1.59, 1.72):
                for x in np.arange(minx+ox, maxx-.99, 1.10):
                    frame = box(x-.025, y-.025, x+1.025, y+1.625)
                    if local.covers(frame):
                        cells.append((x, y))
            if len(cells) > len(best):
                best, chosen = cells, [ox, oy]
    rotation = np.array([[math.cos(math.radians(angle)), -math.sin(math.radians(angle))], [math.sin(math.radians(angle)), math.cos(math.radians(angle))]])
    selected = sorted(best, key=lambda p: (p[1], p[0]))[:159]
    gradient = np.asarray(plane["gradient"])
    normal = np.r_[-gradient, 1.]
    normal /= np.linalg.norm(normal)
    # Plan widths are corrected by the plane's metric so each module retains
    # its1x1.6m physical form, rather than stretching a sloped XY rectangle.
    x3 = np.r_[rotation[:, 0], gradient @ rotation[:, 0]]
    x3 /= np.linalg.norm(x3)
    y3 = np.cross(normal, x3)
    panels = []
    for x, y in selected:
        xy = rotation @ [x+.5, y+.8]
        centre = np.r_[xy, gradient @ xy+plane["offset"]]+normal*.075
        panels.append({"centre": centre.tolist(), "xAxis": x3.tolist(), "yAxis": y3.tolist(), "normal": normal.tolist(),
            "corners": [(centre+x3*xx+y3*yy).tolist() for xx, yy in [(-.5, -.8), (.5, -.8), (.5, .8), (-.5, .8)]]})
    return {"status": "Estimated layout on correct supported roof; count capped by the former159modelling budget, never forced as a real count",
        "capacity": len(best), "selectedCount": len(panels), "edgeClearanceEstimate": .25, "phase": chosen,
        "modelledArea": len(panels)*1.6, "panels": panels}


def main():
    module = helper()
    OUT.mkdir(parents=True, exist_ok=True)
    capture = module.read("result/blender/saw270/native-visible-meshes.json")
    assembly = module.read("result/blender/saw270/assembly-matrices.json")
    common = np.asarray(assembly["worldTransform"])
    levels = module.read("result/blender/saw270/construction-scope.json")["levels"]
    floors = module.read("result/blender/saw-floors216/surface-plan.json")["floors"]
    raw, family = {}, {}
    for floor in floors:
        z = float(floor["datum"])
        xy = np.asarray(floor["outlineWorld"]) @ common[:2, :2].T+common[:2, 3]
        raw[z] = xy[:-1]
        family[z] = tagged(xy, TAGS[z])
    old_roof = module.read("result/blender/stage83/roof-plan.json")
    old_domain = unary_union([Polygon(np.asarray(triangle)[:, :2]) for triangle in old_roof["sourceRoofTriangles"]])
    old_ring = np.array([[-59.387542872961305, -14.040426550887354], [-65.35756368530886, -16.232138026004037],
        [-67.30122764274125, -12.048807727307583], [-80.26812065693328, 18.413851828796144], [-84.5926978307254, 28.560662182775076],
        [-76.99138384739693, 31.853781592531735], [-76.14454075413661, 28.171125148305727], [-65.03764380659558, 30.2181201989209],
        [-55.152458918813714, 37.027000102996226], [-49.83523157508512, 18.902997917984152], [-60.62293207071024, 7.7884295407258985],
        [-55.444354057862526, 5.841353410367069]])
    # tagged expects its south endpoint after the start; ground has a cyclic
    # endpoint0. Build this reference explicitly to keep all eight rear faces.
    original = {"rear": old_ring[:9], "north": old_ring[8:10], "central": old_ring[9:11],
        "notch": old_ring[10:12], "return": np.array([old_ring[11], old_ring[11]]), "south": np.array([old_ring[11], old_ring[0]])}
    first = {key: np.array(value) for key, value in family[3.45].items()}
    first["rear"] = old_ring[:9].copy()
    first["rear"][0] = first["south"][-1]
    first["north"] = np.vstack([old_ring[8], first["north"]])
    first["rear"][-1] = first["north"][0]
    low_top = {key: np.array(value) for key, value in family[8.1].items()}
    low_top["rear"] = old_ring[:9].copy()
    low_top["rear"][0], low_top["rear"][-1] = low_top["south"][-1], low_top["north"][0]
    planting = Polygon(cad_world(module, T01_PLANTING_CAD, levels[5], common))
    parapet = cad_world(module, T01_PARAPET_CAD, levels[5], common)
    # The cap's inner edge follows the actual full fifth-storey wall, with
    # glazing recessed at its shorter source endpoints. This shares edges.
    a5 = Polygon(raw[18.])
    cap1 = Polygon([family[18.]["rear"][-1], family[18.]["rear"][-2], parapet[3], parapet[4], parapet[0]])
    assert cap1.is_valid and cap1.covers(planting), (cap1.area, planting.difference(cap1).area)
    outer18 = set_precision(a5.union(cap1), 1e-7)
    assert outer18.geom_type == "Polygon"
    # Insert the cap outer chain into the18m rear/north profile, keeping the
    # remaining active fifth-floor corners exactly in their frozen design map.
    outer18_family = {key: np.array(value) for key, value in family[18.].items()}
    outer18_family["rear"] = np.vstack([family[18.]["rear"][:-1], parapet[3], parapet[4], parapet[0]])
    outer18_family["north"] = np.vstack([parapet[0], family[18.]["north"]])
    upper_glass = cad_world(module, [[585.18, 1448.57], [480, 1085], [598.10, 719.05]], levels[6], common)
    six = raw[21.9]
    # Existing guide and same-level CAD corners coincide to sub-millimetres.
    main_points = np.vstack([six[:5], upper_glass[1], six[8:]])
    main_room = Polygon(main_points)
    assert main_room.is_valid
    timber = Polygon(cad_world(module, T02_TIMBER_CAD, levels[6], common))
    outer2 = cad_world(module, T02_OUTER_CAD, levels[6], common)
    cap2 = Polygon([six[3], six[4], upper_glass[1], six[8], outer2[0], outer2[4]])
    assert cap2.is_valid
    assert cap2.intersection(main_room).area < 1e-6
    outer6 = set_precision(main_room.union(cap2), 1e-7)
    assert outer6.geom_type == "Polygon"
    # The rear follows the complete slab border; northern glass and the
    # first upper main-wall endpoint share the same sourced corner.
    full6_family = {key: np.array(value) for key, value in family[21.9].items()}
    full6_family["rear"] = np.vstack([six[14:], six[:4], outer2[4], outer2[0]])
    full6_family["north"] = np.vstack([outer2[0], six[8:10]])
    main_family = {key: np.array(value) for key, value in family[21.9].items()}
    main_family["rear"] = np.vstack([six[14:], six[:5], upper_glass[1], six[8]])
    main_family["north"] = six[8:10]
    profiles = [profile_record("ground-retained", original, 0.), profile_record("first-atrium-enclosure", first, 3.45),
        profile_record("low-roof-enclosure", low_top, 7.8), profile_record("second-active-walls", family[8.1], 7.8),
        profile_record("second", family[8.1], 8.1), profile_record("third", family[11.1], 11.1),
        profile_record("fourth", family[14.1], 14.1), profile_record("fifth-outer-and-T01", outer18_family, 18.),
        profile_record("fifth-occupied", family[18.], 18.), profile_record("sixth-full-slab", full6_family, 21.9),
        profile_record("sixth-occupied", main_family, 21.9)]
    plane = roof_plane(main_room, upper_glass)
    q = module.candidate_to_cad([[0, 0], [1, 0], [0, 1]], levels[6], common)
    matrix = np.linalg.inv((q[1:]-q[0]).T)
    angle = math.degrees(math.atan2(matrix[1, 0], matrix[0, 0]))
    pv = pv_layout(main_room, plane, angle)
    cap0 = shape(profiles[2]["polygon"]).difference(shape(profiles[3]["polygon"]))
    cap1 = shape(profiles[7]["polygon"]).difference(shape(profiles[8]["polygon"]))
    cap2 = shape(profiles[9]["polygon"]).difference(shape(profiles[10]["polygon"]))
    report = {"status": "source-layered-envelope-input-pending-native-mesh-proof", "candidateAccepted": False,
        "baselineSha256": capture["nativeSha256"], "commonTransform": common.tolist(), "profiles": profiles,
        "roofCaps": {"lowRooflights": cap0.__geo_interface__, "T01Structure": cap1.__geo_interface__, "T01Planting": planting.__geo_interface__,
            "T02Structure": cap2.__geo_interface__, "T02Timber": timber.__geo_interface__, "mainRoom": main_room.__geo_interface__},
        "upperGlass": upper_glass.tolist(), "mainRoofPlane": plane, "pv": pv,
        "opaqueProjections": [{"name": "source-T02-opaque-projection", "xy": cad_world(module, OPAQUE_T02_CAD, levels[6], common).tolist()},
            {"name": "source-ST02-opaque-projection", "xy": cad_world(module, OPAQUE_ST02_CAD, levels[6], common).tolist()}],
        "sourcePolicies": {"floorDatums": "Retained estimates; source041relativeFFLs3.45/8.1/11.1/14.1/18/21.9, not a2026survey",
            "lowRoof": "7.8m uses the existing estimated curtain-head datum to close documented lower rooflight/plantroom voids below the second8.1m active-wall plan; rooflight pitch/detail remain estimated",
            "primaryWallThickness": .23, "floorFinishInset": .20,
            "sourceTraceUncertainty": .15, "designHeldOutResidual": .1536441011, "geographicHeldOutResidual": .433499,
            "opaqueProjectionFunctions": "Unclassified source opaque masses, not asserted as lift overruns.28.9m top retains the existing/source-section chimney-top estimate.",
            "openings": "Saved native source-derived opening/screen pattern retained in corresponding wall parameters; exact layout and brick dimensions are not an as-built schedule"},
        "referenceGroundArea": old_domain.area,
        "areas": {"lowRooflights": cap0.area, "T01Structure": cap1.area, "T01Planting": planting.area, "T02Structure": cap2.area, "T02Timber": timber.area, "mainRoom": main_room.area}}
    (OUT/"mass-plan.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print("SAW270_LAYERED_MASS", report["areas"], "PV", pv["selectedCount"], pv["capacity"], flush=True)


if __name__ == "__main__":
    main()

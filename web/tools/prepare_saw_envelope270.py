"""Build complete SAW270 CPU construction inputs in the proven design frame.

Native269 is read-only. All original finishes are rebound by name. Floor/slab
edges follow the new source envelope, never the rejected old extrusion. Source
voids drive the terraces and upper roof; opening patterns remain traceable to
the saved native objects. This writes no public asset or accepted audit.
"""
import json
import re
from pathlib import Path

import numpy as np
import prepare_saw_roofs_complete270 as roofs
import saw_envelope_geometry270 as geometry
from shapely.geometry import Polygon, box, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "result/blender/saw270/complete"
PRIMARY = {"SAW_NEXT_EXTERIOR155_north_fold_pierced_wall": "north", "SAW_SAW_central_return_pierced_wall": "central",
    "SAW_SAW_south_fold_pierced_wall": "south", **{f"SAW_SAW_rear_{i}_pierced_wall": "rear" for i in range(8)}}


def source_record(row, source, owner=None):
    row["originalObject"] = source["name"]
    row["sourceObject"] = source["name"]
    row["retainedSourceName"] = source["name"]
    row["destinationCollection"] = owner or source["owners"][0]
    row["name"] = "SAW270_Rebuilt_"+source["name"]
    row["worldMatrix"] = np.eye(4).tolist()
    return row


def primary_walls(objects, envelope, refs):
    result, proof = [], []
    for name, family in PRIMARY.items():
        obj = objects[name]
        edge = int(re.search(r"rear_(\d+)", name).group(1)) if family == "rear" else None
        holes, (minimum, maximum), old_area = geometry.opaque_holes(obj, refs, family, edge)
        pieces = []
        for band, (low, high) in enumerate(geometry.BAND_RANGES):
            domain = envelope.domain(family, band).intersection(box(minimum, low, maximum, high))
            mask = domain.difference(holes)
            for a, b, soffit in geometry.cap_bearing_ranges(envelope, family, band, minimum, maximum):
                mask = mask.difference(box(a, soffit, b, high+.01))
            if family == "rear":
                mask = mask.difference(geometry.glass_cut(envelope, band))
            piece = geometry.wall_mesh(name, family, band, mask, envelope, obj["materials"])
            if piece:
                pieces.append(piece)
        row = source_record(geometry.merge_meshes(name, pieces, obj["materials"]), obj)
        row["sourceOpeningPolicy"] = "Original planar aperture mask retained at source Z; roof-step voids crop the mask and new gable continuation is opaque. No new speculative openings."
        result.append(row)
        proof.append({"source": name, "family": family, "originalOpaqueProjectedArea": old_area,
            "originalOpeningMaskArea": holes.area, "oldParameterRange": [minimum, maximum],
            "newMesh": geometry.edge_proof(row), "newFaces": len(row["polygons"]),
            "individualBands": [geometry.edge_proof(piece) for piece in pieces]})
        print("SAW270_WALL", name, len(row["vertices"]), len(row["polygons"]), flush=True)
    # The later CAD levels distinguish the clear slot from its masonry return.
    pieces = []
    for band in range(4):
        domain = envelope.domain("return", band)
        piece = geometry.wall_mesh("source-brick-return", "return", band, domain, envelope,
            objects["SAW_SAW_south_fold_pierced_wall"]["materials"])
        if piece:
            pieces.append(piece)
    row = geometry.merge_meshes("source-brick-return", pieces, objects["SAW_SAW_south_fold_pierced_wall"]["materials"])
    row = source_record(row, objects["SAW_SAW_south_fold_pierced_wall"])
    row["name"] = "SAW270_Source_classified_notch_brick_return"
    result.append(row)
    return result, proof


def all_floor_surface(obj, matrix):
    vertices = geometry.world(obj, matrix)
    polygons = []
    for face in obj["polygons"]:
        q = vertices[face]
        if np.ptp(q[:, 2]) < 1e-5:
            polygon = Polygon(q[:, :2])
            if polygon.is_valid and polygon.area > 1e-9:
                polygons.append(polygon)
    return unary_union(polygons)


def horizontal_tops(obj, matrix):
    vertices = geometry.world(obj, matrix)
    groups = {}
    for face in obj["polygons"]:
        q = vertices[face]
        if np.ptp(q[:, 2]) > 1e-5 or np.cross(q[1]-q[0], q[-1]-q[0])[2] < 1e-10:
            continue
        polygon = Polygon(q[:, :2])
        if polygon.is_valid and polygon.area > 1e-8:
            groups.setdefault(round(float(q[:, 2].mean()), 4), []).append(polygon)
    return {z: unary_union(parts) for z, parts in groups.items()}


def coordinated_floor(objects, matrices, datum):
    """Recompute only the two existing estimated ST03 arrival/opening planes."""
    source = geometry.read("result/blender/saw-floors216/surface-plan.json")
    contour = np.asarray(next(row for row in source["floors"] if abs(row["datum"]-datum) < .001)["outlineWorld"])
    common = np.asarray(geometry.read("result/blender/saw270/assembly-matrices.json")["worldTransform"])
    contour = Polygon(contour @ common[:2, :2].T+common[:2, 3])
    historical = geometry.read("result/blender/saw-circulation217/lift-stair-conflicts.json")
    cabins = unary_union([Polygon(np.asarray(p) @ common[:2, :2].T+common[:2, 3]) for p in historical["cabinOutlinesWorld"]])
    clear, arrivals = [], []
    for name, matrix in matrices.items():
        if "waist" not in name and not name.endswith("registered_main_treads") and name != "SAW223_ST04_sixth_floor_arrival":
            continue
        for top, polygon in horizontal_tops(objects[name], matrix).items():
            if datum-2.30 < top < datum-.001:
                clear.append(polygon)
            if abs(top-datum) < .001:
                arrivals.append(polygon)
    clearance = unary_union(clear).buffer(.06, join_style=2)
    arrival = unary_union(arrivals)
    result = contour.difference(cabins.buffer(.03, join_style=2)).difference(clearance).difference(arrival.buffer(.003, join_style=2))
    return result, {"recomputedOpening": True, "headroomOpeningEstimateMetres": 2.30,
        "openingLateralMarginMetres": .06, "arrivalSeamMetres": .003,
        "clearanceCutArea": clearance.intersection(contour).area,
        "sourceCabinVoidGeometryMoved": False, "method": "Same233estimated floor-opening policy applied to all actual translated/untranslated stair tops"}


def public_members(objects, matrices, envelope):
    result, proof = [], []
    floor_names = {"SAW233_Coordinated_floor_3.45": (3.45, 0), "SAW233_Coordinated_floor_8.1": (8.1, 1),
        "SAW242_Coordinated_floor_11.1": (11.1, 1), "SAW242_Coordinated_floor_14.1": (14.1, 1), "SAW242_Coordinated_floor_18": (18., 2)}
    common = np.asarray(envelope.plan["commonTransform"])
    source_contours = {float(row["datum"]): Polygon(np.asarray(row["outlineWorld"]) @ common[:2, :2].T+common[:2, 3])
        for row in geometry.read("result/blender/saw-floors216/surface-plan.json")["floors"]}
    caps = envelope.plan["roofCaps"]
    opaque = Polygon(envelope.plan["opaqueProjections"][0]["xy"])
    for name, matrix in matrices.items():
        obj = objects[name]
        if name in floor_names:
            datum, band = floor_names[name]
            before = all_floor_surface(obj, matrix)
            inside = envelope.polygon_at(band, datum).buffer(-.20, join_style=2)
            floor_proof = {}
            if datum in (8.1, 11.1):
                coordinated, floor_proof = coordinated_floor(objects, matrices, datum)
                after = coordinated.intersection(inside)
            else:
                after = before.intersection(inside)
            continuation = Polygon()
            if datum in (8.1, 11.1, 14.1, 18.):
                # A straight-chord guide contour cannot support the newly
                # source-interpolated north curve. Rebuild the whole floor as
                # one surface; extend only outside its original outline, so
                # every existing internal stair/lift opening remains untouched.
                continuation = inside.difference(source_contours[datum])
                assert continuation.intersection(source_contours[datum].buffer(-1e-6)).area < 1e-9
                after = after.union(continuation)
            row = geometry.surface_mesh(name, after, lambda _x, _y, z=datum: z, obj["materials"][0])
            proof.append({"source": name, "datum": datum, "sameHeightBothWindingsCounted": True,
                "beforeArea": before.area, "afterArea": after.area, "removedArea": before.difference(after).area,
                "filledOldOpeningArea": after.difference(before).area, "northCurveContinuationArea": continuation.area,
                "continuationInsideOriginalContourArea": continuation.intersection(source_contours[datum]).area, **floor_proof,
                "sourceExteriorPolicy": "0.20m finish inset within the retained0.23m wall thickness; only source-registered walls are used"})
        elif name == "SAW223_Sixth_floor_ST04_aperture":
            before = all_floor_surface(obj, matrix)
            main = shape(caps["mainRoom"])
            cap = shape(caps["T02Structure"])
            timber = shape(caps["T02Timber"])
            room = before.intersection(main.buffer(-.20, join_style=2))
            deck = cap.difference(opaque.buffer(.02))
            # A real metal sill joins the inward floor finish to the exterior
            # deck through the glazing base, entirely within its0.23m wall zone.
            sill = main.difference(main.buffer(-.20, join_style=2)).intersection(cap.buffer(.201, join_style=2))
            sill = sill.difference(opaque.buffer(.02))
            footprint = unary_union([room, deck, sill])
            wood = deck.intersection(timber)
            metal = sill.difference(deck)
            concrete = footprint.difference(unary_union([wood, metal]))
            materials = [obj["materials"][0], "SAW_V83_deck", "SAW_V83_metal"]
            row = roofs.solid_finish(name, footprint, [(concrete, 0), (wood, 1), (metal, 2)],
                21.9, .18, materials[0], materials)
            row["publicInteriorDisplayGroup"] = "floors"
            row["publicFloorDatum"] = 21.9
            proof.append({"source": name, "datum": 21.9, "concreteArea": concrete.area,
                "woodArea": wood.area, "metalSillArea": metal.area,
                "coplanarConcreteWoodOverlap": concrete.intersection(wood).area,
                "structuralTop": 21.9, "structuralSoffit": 21.72,
                "finishOwnership": "One public floors-group sixth-floor solid owns all finishes; old exterior terrace top/fascia are retired"})
        elif name == "SAW223_ST04_continuous_supported_handrails":
            vertices = geometry.world(obj, matrix)
            base, end = vertices[5600:5608].mean(axis=0), vertices[5608:5616].mean(axis=0)
            direction = (end-base)/np.linalg.norm(end-base)
            vertices[5608:5616] -= direction*.035
            row = {"vertices": vertices.tolist(), "polygons": obj["polygons"],
                "materials": obj["materials"], "materialIndices": obj["materialIndices"],
                "uvLayers": obj["uvLayers"], "smoothFaces": obj["smoothFaces"]}
            proof.append({"source": name, "repair": "Final outer tube terminal shortened35mm along its original3Daxis",
                "changedSourceVertexIndices": list(range(5608, 5616)), "allOtherVerticesUnchanged": True})
        else:
            row = {"name": name, "kind": "retained-native-data", "originalObject": name, "worldMatrix": matrix,
                "materials": obj["materials"], "destinationCollection": obj["owners"][0]}
            row["name"] = "SAW270_Rebuilt_"+name
            result.append(row)
            continue
        result.append(source_record(row, obj))
    return result, proof


def main():
    plan = geometry.read("result/blender/saw270/complete/mass-plan.json")
    capture = geometry.read("result/blender/saw270/native-visible-meshes.json")
    assembly = geometry.read("result/blender/saw270/assembly-matrices.json")
    assert plan["baselineSha256"] == capture["nativeSha256"] == assembly["nativeSha256"]
    objects = {obj["name"]: obj for obj in capture["objects"]}
    envelope = geometry.Envelope(plan)
    refs = geometry.reference_paths(plan)
    walls, wall_proof = primary_walls(objects, envelope, refs)
    public, floor_proof = public_members(objects, assembly["worldMatrices"], envelope)
    result = {"status": "complete-source-envelope-in-progress-not-accepted", "baselineSha256": capture["nativeSha256"],
        "objects": walls+public, "wallProof": wall_proof, "floorProof": floor_proof, "candidateAccepted": False}
    (OUT/"envelope-parts.json").write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"))+"\n")
    (OUT/"construction-proof.json").write_text(json.dumps({key: value for key, value in result.items() if key != "objects"}, ensure_ascii=False, indent=2)+"\n")
    print("SAW270_ENVELOPE_PARTS", len(result["objects"]), flush=True)


if __name__ == "__main__":
    main()

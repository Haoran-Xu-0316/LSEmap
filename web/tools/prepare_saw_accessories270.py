"""Remap saved SAW facade hardware with the complete source envelope.

Only connected source boxes/tubes/panes are clipped. Materials and per-component
colour slots remain unchanged. Roofhouse/notch curtains are rebuilt separately,
so old opaque hardware cannot remain in a source-supported clear wall.
"""
from collections import Counter
from itertools import pairwise

import numpy as np
import saw_envelope_geometry270 as geometry


def cut(piece, normal, offset, keep_above):
    if not piece[0]:
        return piece
    return geometry.clip_convex_mesh(*piece, normal, float(offset), keep_above)


def subtract_uv_box(pieces, minimum, maximum, top):
    output = []
    for piece in pieces:
        left = cut(piece, [1, 0, 0], minimum, False)
        right = cut(piece, [1, 0, 0], maximum, True)
        middle = cut(cut(piece, [1, 0, 0], minimum, True), [1, 0, 0], maximum, False)
        middle = cut(middle, [0, 0, 1], top, False)
        output.extend(part for part in [left, middle, right] if len(part[0]) >= 3)
    return output


def outside_glass(pieces, envelope, band):
    if band not in (2, 3):
        return pieces
    low, high = geometry.BAND_RANGES[band]
    ua = envelope.glass_interval(band, low)*envelope.lengths["rear"]
    ub = envelope.glass_interval(band, high)*envelope.lengths["rear"]
    slope = (ub-ua)/(high-low)
    output = []
    for piece in pieces:
        left = cut(piece, [1, 0, -slope[0]], ua[0]-slope[0]*low, False)
        right = cut(piece, [1, 0, -slope[1]], ua[1]-slope[1]*low, True)
        output.extend(part for part in [left, right] if len(part[0]) >= 3)
    return output


def prepare(objects, envelope, refs, excluded):
    output, proof, retired = [], [], []
    notch_tokens = ("glazed_notch_return",)
    for name, obj in objects.items():
        if name in excluded or name.startswith("SHEFFIELD") or name == "SAW_SAW_floor_0":
            continue
        if any(token in name for token in notch_tokens):
            retired.append({"source": name, "reason": "Distinct CAD clear slot and masonry return replace the old all-glass notch"})
            continue
        vertices_old = geometry.world(obj)
        groups = geometry.components(obj)
        component_of = {}
        for group_index, indices in enumerate(groups):
            for index in indices:
                component_of[index] = group_index
        group_faces = [[] for _ in groups]
        for index, face in enumerate(obj["polygons"]):
            group_faces[component_of[face[0]]].append(index)
        pieces_records = []
        families = Counter()
        max_vertices = 0
        for group_index, indices in enumerate(groups):
            if not group_faces[group_index]:
                continue
            selected = vertices_old[indices]
            family = geometry.classify(name, selected, refs)
            families[family] += 1
            if family == "notch":
                continue
            assert len(indices) <= 24, (name, len(indices), "source component is not one convex box/tube/pane")
            max_vertices = max(max_vertices, len(indices))
            coordinates, _ = geometry.project(selected, refs[family])
            length = envelope.lengths[family]
            lookup = {old: new for new, old in enumerate(indices)}
            source_faces = [[lookup[i] for i in obj["polygons"][face_index]] for face_index in group_faces[group_index]]
            slots = {obj["materialIndices"][face_index] for face_index in group_faces[group_index]}
            assert len(slots) == 1, (name, "mixed source colour within one solid", slots)
            material_slot = next(iter(slots))
            for band, (low, high) in enumerate(geometry.BAND_RANGES):
                if selected[:, 2].max() <= low+1e-7 or selected[:, 2].min() >= high-1e-7:
                    continue
                levels = sorted({low, high, *[row["datum"] for row in envelope.bands[band] if low < row["datum"] < high]})
                for za, zb in pairwise(levels):
                    if selected[:, 2].max() <= za+1e-7 or selected[:, 2].min() >= zb-1e-7:
                        continue
                    piece = cut((coordinates.tolist(), source_faces), [0, 0, 1], za, True)
                    piece = cut(piece, [0, 0, 1], zb, False)
                    if len(piece[0]) < 3:
                        continue
                    parts = [piece]
                    if family == "north" and band == 2:
                        minimum = envelope.profiles["sixth-full-slab"]["families"][family]["t"][0]*length
                        parts = [cut(part, [-3.6/minimum, 0, 1], 18.3, False) for part in parts]
                    if family == "north" and band == 3:
                        minimum = envelope.profiles["sixth-full-slab"]["families"][family]["t"][0]*length
                        parts = [cut(part, [1, 0, 0], minimum, True) for part in parts]
                        split = envelope.profiles["sixth-occupied"]["families"][family]["t"][0]*length
                        parts = [new for part in parts for new in [cut(part, [1, 0, 0], split, False), cut(part, [1, 0, 0], split, True)] if len(new[0]) >= 3]
                    minimum, maximum = float(coordinates[:, 0].min()), float(coordinates[:, 0].max())
                    for a, b, soffit in geometry.cap_bearing_ranges(envelope, family, band, minimum, maximum):
                        parts = subtract_uv_box(parts, a, b, soffit)
                    if family == "rear":
                        parts = outside_glass(parts, envelope, band)
                    for coordinates2, faces2 in parts:
                        if len(coordinates2) < 3:
                            continue
                        mapped = [envelope.accessory_point(family, u/length, z, n, band).tolist() for u, n, z in coordinates2]
                        if band == 3:
                            centre_t = float(np.mean(np.asarray(coordinates2)[:, 0])/length)
                            if family == "north" and centre_t < envelope.profiles["sixth-occupied"]["families"][family]["t"][0]:
                                full = envelope.profiles["sixth-full-slab"]["families"][family]
                                main = envelope.profiles["sixth-occupied"]["families"][family]
                                left, right = np.asarray(full["xy"][0]), np.asarray(main["xy"][0])
                                axis = right-left
                                height = envelope.roof_top(right)-.15
                                gradient = (height-22.2)*axis/(axis @ axis)
                                offset = 22.2-gradient @ left
                                clipped = [geometry.clip_convex_mesh(mapped, faces2, [-gradient[0], -gradient[1], 1], offset, False)]
                            elif envelope.folded_roof is not None:
                                clipped = envelope.folded_roof.clip_hardware(mapped, faces2, geometry)
                            else:
                                gradient, offset = envelope.gradient, envelope.roof_offset-.15
                                clipped = [geometry.clip_convex_mesh(mapped, faces2, [-gradient[0], -gradient[1], 1], offset, False)]
                        else:
                            clipped = [(mapped, faces2)]
                        for vertices3, faces3 in clipped:
                            if faces3:
                                pieces_records.append(geometry.clean_mesh({"vertices": vertices3, "polygons": faces3, "materialIndices": [material_slot]*len(faces3)}))
        if pieces_records:
            row = geometry.merge_meshes("SAW270_Rebuilt_"+name, pieces_records, obj["materials"])
            row.update(originalObject=name, destinationCollection=obj["owners"][0], sourceObject=name,
                retainedSourceName=name, sourceStatus="Original source component topology/colour remapped through source story profiles; roof voids remove unsupported hardware")
            output.append(row)
        else:
            retired.append({"source": name, "reason": "All source hardware lies in a newly source-confirmed roof/glass/terrace void"})
        proof.append({"source": name, "sourceComponents": len(groups), "families": dict(families), "maximumSourceComponentVertices": max_vertices,
            "retainedPieceCount": len(pieces_records), "newVertices": sum(len(row["vertices"]) for row in pieces_records), "allOriginalMaterialsRetained": True})
        print("SAW270_HARDWARE", name, len(groups), len(pieces_records), flush=True)
    return output, proof, retired

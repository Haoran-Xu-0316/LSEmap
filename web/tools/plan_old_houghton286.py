"""Register shallow raised ashlar caps to the twenty retained Houghton fan stones."""

import hashlib
import json
from pathlib import Path

import numpy as np
from shapely import Polygon, union_all

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "result/blender/old-houghton286"
CAPTURE = ROOT / "result/blender/old-entry276/native-inspection.json"
PROTECTED = ROOT / "result/blender/stage284/baseline-state.json"
RELEASE = ROOT / "result/blender/stage284/building-refinement.json"
FRONT_PHOTO = (
    ROOT / "data/collections/campus_photos_round2/images/OLD/OLD_old_webbyates_01.jpg"
)
OBLIQUE_PHOTO = ROOT / "data/collections/old-user-reference/houghton-entrance.png"
SOURCE = "OLD194_STONE_OLD_V112_entry_V103_curved_limestone_arch"
JOINTS = "OLD_V112_entry_D5_arch69_joint"
ADDITION = "OLD286_Houghton_raised_outer_arch_stones"
BASELINE_SHA256 = "7645e79fb70b42062e5b0b96cb5afa59ca2e1f2461f704d79856c6f793064ed8"
PROJECTION_M = 0.035
CHAMFER_INSET_M = 0.011
BED_CONTACT_M = 0.001


def sha256(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def fan_faces(row):
    mesh = row["nativeMesh"]
    vertices = np.array(mesh["verticesEntranceFrame"])
    fan = [
        (face, vertices[face["vertices"]])
        for face in mesh["faces"]
        if len(face["vertices"]) > 4
    ]
    assert len(fan) == 20
    assert max(np.ptp(vertices[:, 1]) for _, vertices in fan) < 0.00002
    assert np.ptp([vertices[:, 1].mean() for _, vertices in fan]) < 0.00002
    return fan


def inset_shape(points):
    # Walk the same source edges on both rings so each original radial joint
    # survives. Mitre the offset lines at the original corners.
    edges = np.roll(points, -1, axis=0) - points
    unit_edges = edges / np.linalg.norm(edges, axis=1)[:, None]
    inward = np.column_stack((-unit_edges[:, 1], unit_edges[:, 0]))
    previous = np.roll(inward, 1, axis=0)
    denominator = 1 + np.sum(previous * inward, axis=1)
    assert denominator.min() > 0.1
    return points + CHAMFER_INSET_M * (previous + inward) / denominator[:, None]


def fabricate_plan(stone, joint):
    original = fan_faces(stone)
    mortar = fan_faces(joint)
    parts = []
    for (face, vertices), (joint_face, joint_vertices) in zip(original, mortar):
        outline = vertices[:, (0, 2)]
        if not Polygon(outline).exterior.is_ccw:
            outline = outline[::-1]
            vertices = vertices[::-1]
        original_shape = Polygon(outline)
        crown = inset_shape(outline)
        crown_shape = Polygon(crown)
        assert (
            original_shape.is_valid
            and crown_shape.is_valid
            and original_shape.contains(crown_shape)
        )
        assert crown_shape.area > original_shape.area * 0.85

        joint_shape = Polygon(joint_vertices[:, (0, 2)])
        # The two old arcs sample slightly different chords. Check full
        # backing under the raised face and allow that inherited edge sliver.
        assert crown_shape.difference(joint_shape).area < 1e-8
        bed_fraction = (
            original_shape.intersection(joint_shape).area / original_shape.area
        )
        assert bed_fraction > 0.998
        face_depth = float(vertices[:, 1].mean())
        joint_depth = float(joint_vertices[:, 1].mean())
        assert 0.011 < face_depth - joint_depth < 0.012
        k = crown_shape.representative_point()
        parts.append(
            {
                "sourceFace": face["index"],
                "jointFace": joint_face["index"],
                "materialIndex": face["materialIndex"],
                "outlineXZ": outline.tolist(),
                "frontXZ": crown.tolist(),
                "originalFaceDepthM": face_depth,
                "originalJointDepthM": joint_depth,
                "rearDepthM": joint_depth - BED_CONTACT_M,
                "frontDepthM": face_depth + PROJECTION_M,
                "centreProbeXZ": list(k.coords[0]),
                "sourceOutlineAreaM2": original_shape.area,
                "frontAreaM2": crown_shape.area,
                "rearOutlineJointBedFraction": bed_fraction,
            }
        )

    original_union = union_all([Polygon(row["outlineXZ"]) for row in parts])
    assert (
        abs(original_union.area - sum(row["sourceOutlineAreaM2"] for row in parts))
        < 1e-8
    )
    joint_union = union_all([Polygon(verts[:, (0, 2)]) for _, verts in mortar])
    gap_components = list(joint_union.difference(original_union).geoms)
    gaps = []
    for piece in sorted(gap_components, key=lambda geometry: -geometry.area):
        if piece.geom_type == "Polygon" and piece.area > 0.004:
            point = piece.representative_point()
            if point.distance(original_union) > 0.001:
                gaps.append([point.x, point.y])
    assert len(gaps) > 5
    return parts, gaps[:20]


def main():
    capture = json.loads(CAPTURE.read_text())
    baseline = json.loads(PROTECTED.read_text())
    accepted = json.loads(RELEASE.read_text())
    assert accepted["sourceModelSha256"] == BASELINE_SHA256
    records = {
        row["name"]: row
        for row in capture["objects"]
        if row["name"] in (SOURCE, JOINTS)
    }
    for name, row in records.items():
        assert row["fingerprint"] == baseline["fingerprints"][name]
        assert (
            name not in accepted["archivedObjects"] and not baseline["visibility"][name]
        )
    stone = records[SOURCE]
    joint = records[JOINTS]
    parts, gaps = fabricate_plan(stone, joint)
    width = sum(len(part["outlineXZ"]) for part in parts)
    triangle_count = 4 * width - 4 * len(parts)
    assert triangle_count < 900
    source_paths = [CAPTURE, PROTECTED, RELEASE, FRONT_PHOTO, OBLIQUE_PHOTO]
    plan = {
        "baselineSha256": BASELINE_SHA256,
        "captureBaselineSha256": capture["baselineSha256"],
        "sourceObject": SOURCE,
        "jointObject": JOINTS,
        "addedObject": ADDITION,
        "targetCollection": "OLD_EXTERIOR",
        "sourceFingerprints": {
            name: row["fingerprint"] for name, row in records.items()
        },
        "materials": stone["materials"],
        "frame": {key: capture["frame"][key] for key in ("right", "outward")},
        "sourceHashes": {
            str(path.relative_to(ROOT)): sha256(path) for path in source_paths
        },
        "sourceEvidence": {
            "publicProject": "https://webbyates.com/projects/the-old-building/",
            "photographyCredit": "Damian Griffiths",
            "projectCompletionYear": 2024,
            "photoCaptureDates": None,
            "observations": [
                "Front project photograph shows the raised outer radial stones casting repeated shadows into the street-side joints.",
                "The oblique user reference shows the physical radial side faces from a separate viewpoint.",
            ],
            "limits": "The sources establish the visible three-dimensional edge. The shallow projection and mitre are visual estimates. Existing block station lines, footprint and materials provide the registration. No photo pixels are used as textures.",
        },
        "projectionAboveOriginalM": PROJECTION_M,
        "chamferInsetM": CHAMFER_INSET_M,
        "overlapBehindJointBedM": BED_CONTACT_M,
        "triangles": triangle_count,
        "stones": parts,
        "clearJointProbeXZ": gaps,
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    print("OLD_HOUGHTON286_PLAN", len(parts), triangle_count, len(gaps), flush=True)


if __name__ == "__main__":
    main()

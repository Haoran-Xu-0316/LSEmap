"""Fit the photographed SAW entrance timber screens and restore clear low glazing."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import sha, write

ROOT = Path(__file__).resolve().parents[2]
NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v291.blend"
BASE_SHA = "ab0fa53c987f464c7025a8901d7aff1f565bc7ad6a6baa360b549d2d118db7e6"
OUT = NATIVE / "saw-exterior292"
OWNER = "SAW_EXTERIOR"
PHOTOS = ROOT / "data/collections/saw-entrance-2026"
MULLIONS = "SAW276_Rebuilt_SAW_D5_curtain82_central_return_mullions"
SOURCES = {
    "central_return": "SAW276_Rebuilt_SAW206_central_return_clear_glazing",
    "glazed_notch_return": "SAW276_Rebuilt_SAW206_glazed_notch_return_clear_glazing",
}
NAMES = {key: f"SAW292_{key}_entrance_glazing" for key in SOURCES}
TIMBER = "SAW292_Sheffield_jatoba_louvres"
UP = Vector((0, 0, 1))
FIN_OFFSETS = (-0.225, -0.135, -0.045, 0.045, 0.135, 0.225)


def plane(source):
    face = max(source.data.polygons, key=lambda polygon: polygon.area)
    normal = source.matrix_world.to_3x3() @ face.normal
    normal.z = 0
    normal.normalize()
    if normal.x < 0:
        normal.negate()
    origin = source.matrix_world @ source.data.vertices[face.vertices[0]].co
    origin.z = 0
    return origin, normal.cross(UP), normal


def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
        [tuple(face.vertices) for face in obj.data.polygons],
    )


def sections():
    # The two height intervals register independently to the original mullions.
    # Slight horizontal movement between ground and transom follows live geometry.
    return (
        (-5.58, -6.04, 0.20, 3.30), (-6.04, -6.04, 3.61, 5.86),
        (-3.20, -3.65, 0.20, 3.30), (-3.65, -3.65, 3.61, 7.52),
        (-0.83, -1.23, 0.20, 3.30), (-1.23, -1.23, 3.61, 7.52),
    )


def section_coords(section, fraction):
    bottom_anchor, top_anchor, bottom, top = section
    return bottom_anchor + (top_anchor - bottom_anchor) * fraction, bottom + (top - bottom) * fraction


def install(obj):
    bpy.data.collections[OWNER].objects.link(obj)
    obj["destinationCollection"] = OWNER
    return obj


def timber_louvres(source):
    origin, along, normal = plane(source)
    sash = tree(bpy.data.objects[MULLIONS])
    pane = tree(source)
    vertices, faces = [], []

    def point(x, depth, z):
        return origin + along * x + normal * depth + UP * z

    def depth_at(mesh, x, z):
        hit, _, _, _ = mesh.ray_cast(point(x, 1.5, z), -normal, 3.0)
        return None if hit is None else (hit - origin).dot(normal)

    def spine(seed, z):
        hits = [x for i in range(-22, 23) if depth_at(sash, x := seed + i*0.01, z) is not None]
        assert hits and hits[-1] - hits[0] < 0.17, (seed, z, hits)
        return (hits[0] + hits[-1]) / 2

    def box(lower, upper):
        first = len(vertices)
        for x, near, far, z, width in (lower, upper):
            vertices.extend(point(x+dx, depth, z) for dx, depth in (
                (-width/2, near), (width/2, near), (width/2, far), (-width/2, far),
            ))
        for loop in ((0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
                     (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)):
            faces.append(tuple(first + i for i in reversed(loop)))

    records = []
    for x0, x1, z0, z1 in sections():
        section = (spine(x0, z0), spine(x1, z1), z0, z1)
        def level(t):
            return section_coords(section, t)

        attachments = []
        for fraction in (0.12, 0.88):
            x, z = level(fraction)
            depth = depth_at(sash, x, z)
            assert depth is not None, (section, x, z)
            attachments.append((fraction, depth))

        def clearance(x, z):
            candidates = [depth_at(pane, x + offset, z) for offset in FIN_OFFSETS]
            return max((depth for depth in candidates if depth is not None), default=-1.0)

        (x0, z0), (x1, z1) = level(0), level(1)
        slope = (attachments[1][1] - attachments[0][1]) / 0.76
        near0 = max(attachments[0][1] - 0.12 * slope + 0.054, clearance(x0, z0) + 0.045)
        near1 = max(near0 + slope, clearance(x1, z1) + 0.045)
        for offset in FIN_OFFSETS:
            box((x0+offset, near0, near0+0.108, z0, 0.055),
                (x1+offset, near1, near1+0.108, z1, 0.055))

        for fraction, contact in attachments:
            x, z = level(fraction)
            near = near0 + (near1 - near0) * fraction
            assert near - contact < 0.24, (x, z, near, contact)
            box((x, near-0.025, near+0.024, z-0.024, 0.505),
                (x, near-0.025, near+0.024, z+0.024, 0.505))
            box((x, contact-0.008, near-0.018, z-0.022, 0.046),
                (x, contact-0.008, near-0.018, z+0.022, 0.046))

        records.append({"section": list(section), "bladeDepths": [near0, near1],
                        "anchors": [list(entry) for entry in attachments]})

    mat = bpy.data.materials["SAW_V82_jatoba"].copy()
    mat.name = "SAW292_jatoba_screen_brown"
    mat.diffuse_color = (0.116, 0.054, 0.027, 1)
    shader = next(node for node in mat.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = 0.53
    mesh = bpy.data.meshes.new(TIMBER)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    return install(bpy.data.objects.new(TIMBER, mesh)), records


def clear_finish(source):
    material = source.data.materials[0].copy()
    material.name = "SAW292_Sheffield_entrance_glazing_clear"
    material.diffuse_color = (0.51, 0.57, 0.58, 1)
    material["webOpacity"] = 0.30
    shader = next(node for node in material.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Roughness"].default_value = 0.14
    return material


def entrance_glass(source, name, material):
    result = source.copy()
    result.name = name
    result.data = source.data.copy()
    result.data.name = name
    result["originalObject"] = source.name
    result.data.materials.append(material)
    for face in result.data.polygons:
        if max((result.matrix_world @ result.data.vertices[i].co).z for i in face.vertices) < 7.85:
            face.material_index = 1
    return install(result)


def verify_fit(timber, records, replacements):
    source = bpy.data.objects[SOURCES["central_return"]]
    origin, along, normal = plane(source)
    blade_surface = tree(timber)
    pane_surface = tree(source)

    def ray(mesh, x, z, distance=3.0):
        near = origin + along*x + UP*z + normal*1.5
        return mesh.ray_cast(near, -normal, distance)[0]

    openings = 0
    wood_sightlines = 0
    for item in records:
        offsets = FIN_OFFSETS
        for t in (0.30, 0.51, 0.70):
            x, z = section_coords(item["section"], t)
            for offset in offsets:
                hit = ray(blade_surface, x+offset, z)
                assert hit is not None, (x, offset, z)
                glass = ray(pane_surface, x+offset, z)
                assert glass is None or (hit-glass).dot(normal) > 0.02
                wood_sightlines += 1
            for left, right in zip(offsets, offsets[1:]):
                assert ray(blade_surface, x+(left+right)/2, z) is None
                openings += 1
        for t, original_depth in item["anchors"]:
            x, z = section_coords(item["section"], t)
            point = origin + along*x + UP*z + normal*(original_depth-0.04)
            hit = blade_surface.ray_cast(point, normal, 0.30)[0]
            assert hit is not None and abs((hit-point).length - 0.032) < 0.001
    changed_faces = 0
    for family, replacement in replacements.items():
        original = bpy.data.objects[SOURCES[family]]
        assert replacement.matrix_world == original.matrix_world
        assert [vertex.co for vertex in replacement.data.vertices] == [vertex.co for vertex in original.data.vertices]
        assert [tuple(face.vertices) for face in replacement.data.polygons] == [tuple(face.vertices) for face in original.data.polygons]
        for face in replacement.data.polygons:
            changed_faces += face.material_index == 1
            if face.material_index == 1:
                material = replacement.data.materials[face.material_index]
                assert material.get("webOpacity") == 0.30
    return {"screenGroups": 3, "timberFins": 36, "frameContactRays": 12,
            "visibleWoodRays": wood_sightlines, "openGapRays": openings,
            "retunedLowPaneFaces": changed_faces, "originalPaneGeometryPreserved": True}


def build():
    assert sha(BASE) == BASE_SHA and Path(bpy.data.filepath) == BASE
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()
    originals = {key: bpy.data.objects[name] for key, name in SOURCES.items()}
    assert all(not obj.hide_render and obj.data.materials[0].get("webOpacity") == 0.55
               for obj in originals.values())
    timber, records = timber_louvres(originals["central_return"])
    clear = clear_finish(originals["central_return"])
    replacements = {key: entrance_glass(obj, NAMES[key], clear) for key, obj in originals.items()}
    bpy.context.view_layer.update()
    proof = verify_fit(timber, records, replacements)
    timber.data.calc_loop_triangles()
    added = [timber, *replacements.values()]
    component = OUT / "component.blend"
    bpy.data.libraries.write(str(component), set(added), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "building": "SAW", "destinationCollection": OWNER, "baselineSha256": BASE_SHA,
        "componentPath": str(component.relative_to(ROOT)), "componentSha256": sha(component),
        "addedObjects": [obj.name for obj in added], "archivedObjects": list(SOURCES.values()),
        "changedObjects": [], "fit": proof, "sections": records,
        "triangleDelta": len(timber.data.loop_triangles), "addedTextureCount": 0,
        "replacementMaterialBindings": {obj.name: [mat.name for mat in obj.data.materials]
                                        for obj in replacements.values()},
        "sourceHashes": {str(path.relative_to(ROOT)): sha(path) for path in
                         (PHOTOS / "sheffield-entrance.jpg", PHOTOS / "lse-campus-tour.webp", PHOTOS / "sources.json")},
        "effect": "Three grouped Jatoba vent screens and the existing lower courtyard glass rendered as clear glass.",
        "limitations": "Blade count and sections, optical parameters, and registration to the inherited mullions are photo estimates. The canopy and brick shell are retained.",
    })
    print("SAW292 built", proof, flush=True)


if __name__ == "__main__":
    build()

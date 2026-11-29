"""Register the photographed stone courses and tactile panels at OLD's main entrance."""

import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_ckk_entrance291 import tree
from refine_old_portal218 import components
from refine_portsmouth_exterior207 import material_fingerprint
from review_old_houghton286 import review_scene

NATIVE = ROOT / "result/blender"
BASE = NATIVE / "LSE_campus_detailed_v292.blend"
BASE_SHA = "934bcd79bb4a484025a3358780bbd888ccd1a19d1f632ae81a72810d1a059664"
OUT = NATIVE / "old-houghton-stone293"
OWNER = "OLD_EXTERIOR"
STAIR = "OLD250_long_chamfer_external_four_steps"
LANDING = "OLD174_foyer_outside_threshold"
PREFIX = "OLD293_HOUGHTON_"
NAMES = {STAIR: PREFIX + "granite_stair_courses", LANDING: PREFIX + "jointed_landing_and_tactile_stone"}
PHOTOS = ("data/collections/old-houghton-approach-2026/entrance-treads-survey.jpg",
          "data/collections/campus-photo-evidence-2026/old-houghton-2026-09-21-2848860537-preview.jpg")
SURVEY = "https://www.accessable.co.uk/london-school-of-economics/access-guides/old-building#entrance-main-entrance"
REGISTRATION = read(NATIVE / "old_houghton_next/audit.json")["registration"]
ORIGIN, RIGHT, OUTWARD = (Vector(REGISTRATION[key]) for key in ("origin", "right", "outward"))
UP = Vector((0, 0, 1))
JOINT = 0.008
TACTILE = ((-30.38, -28.83, -0.42, 0.47), (-25.77, -24.22, -0.42, 0.47))


def local(p):
    delta = p - ORIGIN
    return delta.dot(RIGHT), delta.dot(OUTWARD), p.z


def world(x, d, z):
    return ORIGIN + x * RIGHT + d * OUTWARD + z * UP


def open_source():
    proof = read(NATIVE / "stage292/independent-verification.json")
    assert sha(BASE) == proof["sourceModelSha256"] == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    bpy.context.window.scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.view_layer.update()


def finish(name, color, roughness):
    mat = bpy.data.materials.new(PREFIX + name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1)
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    return mat, shader


def stone_finishes():
    stone, shader = finish("gray_stone", (.45, .45, .43), .79)
    nodes = stone.node_tree.nodes
    links = stone.node_tree.links
    uv = nodes.new("ShaderNodeTexCoord")
    grain = nodes.new("ShaderNodeTexNoise")
    grain.inputs["Scale"].default_value = 36
    grain.inputs["Detail"].default_value = 2
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (.386, .397, .384, 1)
    ramp.color_ramp.elements[1].color = (.514, .507, .482, 1)
    relief = nodes.new("ShaderNodeBump")
    relief.inputs["Strength"].default_value = .31
    relief.inputs["Distance"].default_value = .0026
    links.new(uv.outputs["Object"], grain.inputs["Vector"])
    links.new(grain.outputs["Fac"], ramp.inputs[0])
    links.new(grain.outputs["Fac"], relief.inputs["Height"])
    links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    links.new(relief.outputs["Normal"], shader.inputs["Normal"])

    joint, _ = finish("slab_joint", (.235, .239, .229), .89)
    tactile, shader = finish("tactile_stone", (.46, .46, .436), .78)
    uv = tactile.node_tree.nodes.new("ShaderNodeTexCoord")
    rows = tactile.node_tree.nodes.new("ShaderNodeTexBrick")
    rows.offset = 0
    for name, value in {"Scale": 1, "Brick Width": 8.0, "Row Height": .050,
                        "Mortar Size": .010, "Mortar Smooth": .18,
                        "Color1": (.441, .446, .431, 1), "Color2": (.477, .474, .452, 1),
                        "Mortar": (.333, .338, .324, 1)}.items():
        rows.inputs[name].default_value = value
    relief = tactile.node_tree.nodes.new("ShaderNodeBump")
    relief.inputs["Strength"].default_value = .4
    relief.inputs["Distance"].default_value = .0025
    tactile.node_tree.links.new(uv.outputs["UV"], rows.inputs["Vector"])
    tactile.node_tree.links.new(rows.outputs["Color"], shader.inputs["Base Color"])
    tactile.node_tree.links.new(rows.outputs["Color"], relief.inputs["Height"])
    tactile.node_tree.links.new(relief.outputs["Normal"], shader.inputs["Normal"])
    return stone, joint, tactile


def partition(source, indices, x_seams, d_seams, patches):
    bm = bmesh.new()
    by_index = {i: bm.verts.new(source.matrix_world @ source.data.vertices[i].co) for i in indices}
    for p in source.data.polygons:
        if all(i in by_index for i in p.vertices):
            bm.faces.new([by_index[i] for i in p.vertices])
    x_planes = {seam + offset * JOINT / 2 for seam in x_seams for offset in (-1, 1)}
    d_planes = {seam + offset * JOINT / 2 for seam in d_seams for offset in (-1, 1)}
    for left, right, back, front in patches:
        x_planes.update((left, right))
        d_planes.update((back, front))
    for planes, direction in ((x_planes, RIGHT), (d_planes, OUTWARD)):
        for offset in sorted(planes):
            bmesh.ops.bisect_plane(bm, geom=[*bm.verts, *bm.edges, *bm.faces],
                                  plane_co=ORIGIN + direction * offset, plane_no=direction,
                                  dist=.000004, clear_inner=False, clear_outer=False)
    bm.normal_update()
    assert all(edge.is_manifold for edge in bm.edges), source.name
    bm.verts.index_update()
    points = [tuple(v.co) for v in bm.verts]
    faces, slots = [], []
    for face in bm.faces:
        x, d, _ = local(face.calc_center_median())
        top = face.normal.z > .99
        face_x = any(abs(x - seam) < JOINT * .49 for seam in x_seams)
        face_d = top and any(abs(d - seam) < JOINT * .49 for seam in d_seams)
        tactile = top and any(a < x < b and c < d < e for a, b, c, e in patches)
        faces.append(tuple(v.index for v in face.verts))
        slots.append(2 if tactile else 1 if face_x or face_d else 0)
    bm.free()
    return points, faces, slots


def stairs_and_landing(materials):
    objects = []
    for source_name, name in NAMES.items():
        source = bpy.data.objects[source_name]
        assert not source.hide_render and not source.modifiers and source.parent is None
        groups = sorted(components(source, RIGHT, OUTWARD), key=lambda part: part["high"][2])
        assert len(groups) == (4 if source_name == STAIR else 1)
        points, faces, slots = [], [], []
        for index, part in enumerate(groups):
            indices = sorted(part["indices"])
            xs = [local(source.matrix_world @ source.data.vertices[i].co)[0] for i in indices]
            left, right = min(xs), max(xs)
            if source_name == STAIR:
                # Long slab joints continue down each exposed edge; the four rows stagger.
                fractions = (.17, .30, .43, .56, .69, .82)
                stagger = (.012, -.028, .006, -.021)[index]
                xs = [left + (right - left) * (t + stagger) for t in fractions]
                ds, patches = [], ()
            else:
                xs = [left + (right - left) * t for t in (.15, .27, .39, .51, .63, .75, .88)]
                ds, patches = [-2.10, -1.31, -.58, .51], TACTILE
            vertices, polygons, mat_slots = partition(source, indices, xs, ds, patches)
            offset = len(points)
            points.extend(vertices)
            faces.extend(tuple(i + offset for i in face) for face in polygons)
            slots.extend(mat_slots)
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        for material in materials:
            mesh.materials.append(material)
        uv = mesh.uv_layers.new(name="StoneMetres")
        for face, slot in zip(mesh.polygons, slots):
            face.material_index = slot
            for index in face.loop_indices:
                x, d, z = local(mesh.vertices[mesh.loops[index].vertex_index].co)
                if slot == 2:
                    patch = next(p for p in TACTILE if p[0]-.00003 <= x <= p[1]+.00003)
                    coord = (x - patch[0] + .35, d - patch[2])
                else:
                    coord = (x, d if face.normal.z > .5 else z)
                uv.data[index].uv = coord
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        obj["originalObject"] = source_name
        obj["destinationCollection"] = OWNER
        obj["webGeometrySource"] = source.get("webGeometrySource", source_name)
        bpy.data.collections[OWNER].objects.link(obj)
        objects.append(obj)
    return objects


def verify_fit():
    samples = 0
    triangles = 0
    for original_name, name in NAMES.items():
        old, new = bpy.data.objects[original_name], bpy.data.objects[name]
        before, after = tree(old), tree(new)
        old_bm, new_bm = bmesh.new(), bmesh.new()
        old_bm.from_mesh(old.data)
        old_bm.transform(old.matrix_world)
        new_bm.from_mesh(new.data)
        assert all(e.is_manifold for e in new_bm.edges)
        assert abs(new_bm.calc_volume() - old_bm.calc_volume()) < .001
        old_bm.free()
        new_bm.free()
        for x in (-30.9, -30.22, -29.35, -27.28, -25.23, -24.53, -23.70):
            for d in (-2.80, -1.2, -.4, .2, .95, 1.45, 2.0, 2.46, 2.93):
                origin = world(x, d, 2.4)
                prev, *_ = before.ray_cast(origin, -UP, 3.0)
                current, *_ = after.ray_cast(origin, -UP, 3.0)
                assert (prev is None) == (current is None)
                if prev is not None:
                    assert abs(prev.z - current.z) < .000025
                    samples += 1
        new.data.calc_loop_triangles()
        triangles += len(new.data.loop_triangles)
    landing = bpy.data.objects[NAMES[LANDING]]
    checker = tree(landing)
    tactile = 0
    for x0, x1, d0, d1 in TACTILE:
        for sx in (.15, .5, .85):
            for sd in (.15, .5, .85):
                hit, _, index, _ = checker.ray_cast(world(x0+(x1-x0)*sx, d0+(d1-d0)*sd, 2.0), -UP, 2.0)
                assert hit is not None and abs(hit.z-.69) < .000025
                assert landing.data.polygons[index].material_index == 2
                tactile += 1
    return {"matchingTreadAndLandingHeights": samples, "tactilePanelSamples": tactile,
            "externalRises": 4, "tactilePanels": len(TACTILE), "triangles": triangles,
            "allSolidsManifold": True}


def build():
    open_source()
    OUT.mkdir(parents=True, exist_ok=True)
    component = OUT / "component.blend"
    assert not component.exists()
    finishes = stone_finishes()
    objects = stairs_and_landing(finishes)
    fit = verify_fit()
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    write(OUT / "audit.json", {
        "version": 293, "building": "OLD", "destinationCollection": OWNER,
        "baselineSha256": BASE_SHA, "componentPath": str(component.relative_to(ROOT)),
        "componentSha256": sha(component), "fit": fit, "sourcePage": SURVEY,
        "sourceHashes": {p: sha(ROOT / p) for p in PHOTOS}, "changedObjects": [],
        "archivedObjects": list(NAMES), "addedObjects": list(NAMES.values()),
        "addedFingerprints": {o.name: object_fingerprint(o) for o in objects},
        "retainedFingerprints": {name: object_fingerprint(bpy.data.objects[name]) for name in NAMES},
        "replacementMaterialBindings": {o.name: [m.name for m in o.data.materials] for o in objects},
        "webGeometrySources": {o.name: o["webGeometrySource"] for o in objects},
        "newMaterialGraphs": {m.name: material_fingerprint(m) for m in finishes},
        "scope": "Gray stone, slab joints across four retained exterior treads and two tactile panels mapped into the landing. Same surveyed count and accepted 0.16m rises. Panel footprints, joint widths, and colour are photo estimates. No new images.",
    })
    print("OLD293_STONE_SAVED", fit, flush=True)


def review():
    open_source()
    audit = read(OUT / "audit.json")
    component = ROOT / audit["componentPath"]
    assert sha(component) == audit["componentSha256"]
    assert all(object_fingerprint(bpy.data.objects[name]) == digest for name, digest in audit["retainedFingerprints"].items())
    collection = bpy.data.collections[OWNER]
    scene = review_scene(collection, {"frame": {"right": list(RIGHT), "outward": list(OUTWARD)}})
    target = world(-27.3, .96, .85)
    scene.camera.location = target + 10 * OUTWARD + .5 * RIGHT + 4.55 * UP
    scene.camera.rotation_euler = (target - scene.camera.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera.data.ortho_scale = 10.6
    scene.render.resolution_x, scene.render.resolution_y = 1000, 672

    def render(label):
        path = OUT / f"{label}-houghton-stone.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        return str(path.relative_to(ROOT)), sha(path)

    before = render("before")
    with bpy.data.libraries.load(str(component), link=False) as (available, selected):
        assert set(audit["addedObjects"]) <= set(available.objects)
        selected.objects = audit["addedObjects"]
    for obj in selected.objects:
        collection.objects.link(obj)
        assert object_fingerprint(obj) == audit["addedFingerprints"][obj.name]
    for name in NAMES:
        bpy.data.objects[name].hide_render = True
        bpy.data.objects[name].hide_set(True)
    bpy.context.view_layer.update()
    assert all(material_fingerprint(bpy.data.materials[name]) == value for name, value in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    after = render("after")
    write(OUT / "fresh-process-verification.json", {"status": "passed-old-houghton-stone", "freshBlenderProcess": True,
        "baselineSha256": BASE_SHA, "componentSha256": sha(component), "fit": audit["fit"], "views": dict((before, after))})


if __name__ == "__main__":
    build()

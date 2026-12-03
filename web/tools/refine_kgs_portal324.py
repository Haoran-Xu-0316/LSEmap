"""Fit the photographed King’s Chambers portal finishes, curved treads and rails."""

import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v323-verified/LSE_campus_detailed_v323.blend"
BASE_SHA = "e4154b41238f94f929b15a509e9a5e2b8680dca8e79a181377afe870ac90694a"
OUT = ROOT / "result/blender/kgs-portal324"
COMPONENT = OUT / "component.blend"
EVIDENCE = ROOT / "data/collections/kgs-portal324"
COLLECTION = "KGS_EXTERIOR"
PREFIX = "KGS324_"
STEPS = "KGS_D5_entrance_steps_stone"
GLASS = "GLASS181_KGS_NEXT_SHOP153_entrance_real_glass"
GROUND = "SITE216_Expanded_flat_map_datum"
TITLE = "KGS256_curved_portal_inscription"
NUMBERS = "KGS256_seated_portal_numbers"
STONE = {
    "KGS_D5_entrance_side_masonry_stone": "split",
    "KGS_D5_rusticated_portal_pier_stone": "split",
    "KGS_D5_portal_reeded_pilaster_trim": "split",
    "KGS_D5_portal_plinth_trim": "skirt",
    "KGS_D5_arch_spandrel_stone": "granite",
    "KGS_D5_portal_voussoirs_stone": "granite",
}
DOOR = (
    "KGS_NEXT_SHOP153_pierced_timber_door",
    "KGS_D5_door_jamb_wood",
    "KGS_D5_door_center_stile_wood",
    "KGS_D5_door_bottom_panel_wood",
)
PULL = "KGS_D5_door_pull_gold"
ARCHIVE = (*STONE, *DOOR, PULL, STEPS)
SKIRT_TOP = 1.19


def portal_basis():
    door = bpy.data.objects["KGS_D5_entrance_door_wood"]
    corners = [door.matrix_world @ v.co for v in door.data.vertices]
    origin = sum(corners, Vector()) / len(corners)
    origin.z = 0
    lateral = (corners[4] - corners[0]).normalized()
    outward = Vector((-lateral.y, lateral.x, 0))
    return origin, lateral, outward


def at(x, depth, z):
    origin, lateral, outward = portal_basis()
    return origin + lateral * x + outward * depth + Vector((0, 0, z))


def install(obj):
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj["destinationCollection"] = COLLECTION
    obj["sourceVersion"] = 324
    return obj


def material(name, rgb, roughness, metallic=0, grain=0):
    result = bpy.data.materials.new(PREFIX + name)
    result.diffuse_color = (*rgb, 1)
    result.use_nodes = True
    nodes, links = result.node_tree.nodes, result.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = result.diffuse_color
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if grain:
        coord = nodes.new("ShaderNodeTexCoord")
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = 155
        noise.inputs["Detail"].default_value = 2
        links.new(coord.outputs["Object"], noise.inputs["Vector"])
        ramp = nodes.new("ShaderNodeValToRGB")
        for point, center, gain in zip(ramp.color_ramp.elements, (.2, .8), (1-grain, 1+grain)):
            point.position = center
            point.color = (*(min(value * gain, 1) for value in rgb), 1)
        links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
        links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = .24
        bump.inputs["Distance"].default_value = .002
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return result


def replace(name, materials):
    old = bpy.data.objects[name]
    obj = old.copy()
    obj.name = PREFIX + name
    obj.data = old.data.copy()
    obj.data.materials.clear()
    for slot in materials:
        obj.data.materials.append(slot)
    if len(materials) == 2:
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        inverse = obj.matrix_world.inverted()
        bmesh.ops.bisect_plane(
            mesh, geom=[*mesh.verts, *mesh.edges, *mesh.faces], dist=1e-6,
            plane_co=inverse @ Vector((0, 0, SKIRT_TOP)),
            plane_no=obj.matrix_world.to_3x3().transposed() @ Vector((0, 0, 1)),
        )
        for face in mesh.faces:
            z = (obj.matrix_world @ face.calc_center_median()).z
            face.material_index = int(z < SKIRT_TOP)
        mesh.to_mesh(obj.data)
        mesh.free()
    obj["webGeometrySource"] = geometry_policy_name(old)
    return install(obj)


def mesh_object(name, vertices, faces, finish):
    mesh = bpy.data.meshes.new(PREFIX + name)
    mesh.from_pydata(vertices, [], faces)
    normal_mesh = bmesh.new()
    normal_mesh.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(normal_mesh, faces=normal_mesh.faces)
    normal_mesh.to_mesh(mesh)
    normal_mesh.free()
    mesh.materials.append(finish)
    return install(bpy.data.objects.new(mesh.name, mesh))


def step(name, width, edge, bulge, bottom, top, stone):
    contour = [(-width, -.035), (width, -.035)]
    contour.extend(
        (width * math.cos(angle), edge + bulge * math.sin(angle))
        for angle in (math.pi * step / 22 for step in range(23))
    )
    vertices = [at(x, d, z) for z in (bottom, top) for x, d in contour]
    count = len(contour)
    faces = [tuple(reversed(range(count))), tuple(range(count, 2 * count))]
    faces.extend((i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count))
    return mesh_object(name, vertices, faces, stone)


def pipe(name, paths, finish):
    vertices, faces = [], []
    sides = 10
    lateral = portal_basis()[1]
    for points, radius in paths:
        start = len(vertices)
        for i, current in enumerate(points):
            tangent = (points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]).normalized()
            cross = lateral if abs(tangent.dot(lateral)) < .95 else Vector((0, 0, 1))
            cross = (cross - tangent * tangent.dot(cross)).normalized()
            normal = tangent.cross(cross)
            for j in range(sides):
                angle = math.tau * j / sides
                vertices.append(current + radius * (cross * math.cos(angle) + normal * math.sin(angle)))
        end = len(vertices) - sides
        faces.extend((tuple(reversed(range(start, start + sides))), tuple(range(end, end + sides))))
        for ring in range(start, end, sides):
            faces.extend((ring + j, ring + (j + 1) % sides, ring + (j + 1) % sides + sides, ring + j + sides)
                         for j in range(sides))
    obj = mesh_object(name, vertices, faces, finish)
    for face in obj.data.polygons:
        face.use_smooth = len(face.vertices) == 4
    return obj


def build_portal():
    granite = material("warm_grey_granite_stone", (.44, .42, .38), .65, grain=.24)
    skirt = material("polished_red_brown_granite_stone", (.23, .105, .089), .29, grain=.38)
    tread = material("worn_pale_granite_steps_stone", (.50, .45, .34), .74, grain=.23)
    painted = material("warm_vermilion_painted_wood", (.37, .081, .039), .38)
    brass = material("aged_brass_door_pull_metal", (.64, .39, .14), .31, metallic=.70)
    bronze = material("dark_bronze_handrail_metal", (.22, .12, .052), .34, metallic=.67)
    stone_slots = {"split": (granite, skirt), "skirt": (skirt,), "granite": (granite,)}
    objects = [replace(name, stone_slots[finish]) for name, finish in STONE.items()]
    objects.extend(replace(name, (painted,)) for name in DOOR)
    objects.append(replace(PULL, (brass,)))
    objects.append(step("lower_curved_tread_stone", 2.125, .51, .46, -.060, .120, tread))
    objects.append(step("upper_curved_tread_stone", 2.05, .40, .37, .115, .220, tread))
    for side, label in ((-1, "left"), (1, "right")):
        points = [
            (.21, 1.185), (.25, 1.186), (.34, 1.177), (.43, 1.151),
            (.52, 1.102), (.61, 1.036), (.68, .974), (.72, .932),
        ]
        paths = [([at(1.63 * side, depth, z) for depth, z in points], .027)]
        for i in (1, 5):
            depth, z = points[i]
            paths.append(([at(1.765 * side, depth, z - .035), at(1.63 * side, depth, z)], .018))
        objects.append(pipe(f"{label}_curved_handrail_metal", paths, bronze))
    return objects


def tree(obj):
    return BVHTree.FromPolygons(
        [obj.matrix_world @ v.co for v in obj.data.vertices],
        [tuple(face.vertices) for face in obj.data.polygons],
    )


def verify_fit():
    update_scene()
    objects = bpy.data.objects
    active = {obj.name: tree(obj) for obj in bpy.data.collections[COLLECTION].all_objects
              if obj.type == "MESH" and not obj.hide_render and len(obj.data.polygons)}
    assert all(objects[name].hide_render for name in ARCHIVE)
    assert all(not objects[name].hide_render for name in (GLASS, TITLE, NUMBERS))

    _, _, outward = portal_basis()
    hits = []
    for x in (-.83, .83):
        for z in (1.25, 1.68, 2.33):
            start = at(x, 2, z)
            ray_hits = [(distance, name) for name, mesh in active.items()
                        for _, _, _, distance in [mesh.ray_cast(start, -outward, 3)]
                        if distance is not None]
            first = min(ray_hits)
            assert first[1] == GLASS, (x, z, first)
            hits.append(round(2 - first[0], 4))
    ground = tree(objects[GROUND])
    lower = active[PREFIX + "lower_curved_tread_stone"]
    upper = active[PREFIX + "upper_curved_tread_stone"]
    down = Vector((0, 0, -1))
    join = []
    for x in (-1.8, -1, 0, 1, 1.8):
        lower_edge = .51 + .46 * math.sqrt(1 - (x / 2.125) ** 2)
        upper_edge = .40 + .37 * math.sqrt(1 - (x / 2.05) ** 2)
        lower_hit = lower.ray_cast(at(x, lower_edge - .024, 1), down, 1.5)[0]
        upper_hit = upper.ray_cast(at(x, upper_edge - .024, 1), down, 1.5)[0]
        ground_hit = ground.ray_cast(at(x, lower_edge + .024, 1), down, 1.5)[0]
        assert all(hit is not None for hit in (lower_hit, upper_hit, ground_hit))
        assert lower.ray_cast(at(x, lower_edge + .024, 1), down, 1.5)[0] is None
        bottom = lower.ray_cast(at(x, lower_edge - .024, -.10), -down, .20)[0]
        assert bottom.z < ground_hit.z < lower_hit.z < upper_hit.z
        join.append([round(hit.z, 4) for hit in (bottom, ground_hit, lower_hit, upper_hit)])

    bronze_rays = []
    for side, label in ((-1, "left"), (1, "right")):
        rail = active[PREFIX + f"{label}_curved_handrail_metal"]
        pier = active[PREFIX + "KGS_D5_rusticated_portal_pier_stone"]
        for depth, z in ((.25, 1.186), (.61, 1.036)):
            lateral = portal_basis()[1] * side
            start = at(1.56 * side, depth, z - .027)
            rail_hit = rail.ray_cast(start, lateral, .32)[0]
            pier_hit = pier.ray_cast(start, lateral, .32)[0]
            assert rail_hit is not None and pier_hit is not None
            assert rail.find_nearest(pier_hit, .025)[3] is not None
            bronze_rays.append(round((pier_hit - rail_hit).length, 4))
    return {
        "visibleGlassRays": len(hits), "glassDepths": hits, "protectedPortalText": [TITLE, NUMBERS],
        "stepStreetProfilesBottomStreetTreadLanding": join, "groundObject": GROUND,
        "wallRailConnections": bronze_rays, "skirtTop": SKIRT_TOP,
    }


def camera_view():
    return at(2.05, 9.4, 3.55), at(0, .14, 2.58), 39


def web_view():
    eye, target, fov = camera_view()
    convert = lambda value: [round(value.x, 4), round(value.z, 4), round(-value.y, 4)]
    return {
        "code": "KGS", "name": "kgs-portugal-portal", "label": "King’s Chambers花岗岩入口与弧阶",
        "view": {"position": convert(eye), "target": convert(target), "fov": fov},
    }


def render_comparison(added):
    scene = bpy.data.scenes.new("KGS324 portal proof")
    scene.collection.children.link(bpy.data.collections[COLLECTION])
    scene.collection.objects.link(bpy.data.objects[GROUND])
    scene.world = bpy.data.worlds.new("KGS324 daylight")
    scene.world.use_nodes = True
    background = scene.world.node_tree.nodes["Background"]
    background.inputs["Color"].default_value = (.79, .86, .98, 1)
    background.inputs["Strength"].default_value = .70
    sun_data = bpy.data.lights.new("KGS324 daylight sun", "SUN")
    sun_data.energy, sun_data.angle = 1.75, .12
    sun = bpy.data.objects.new(sun_data.name, sun_data)
    direction = -portal_basis()[2] + .4 * portal_basis()[1] + Vector((0, 0, -.76))
    sun.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    camera_data = bpy.data.cameras.new("KGS324 review camera")
    camera_data.sensor_fit = "VERTICAL"
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    camera.location, target, fov = camera_view()
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.angle_y = math.radians(fov)
    scene.camera = camera
    bpy.context.window.scene = scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = 12, True
    scene.render.resolution_x, scene.render.resolution_y = 1050, 860
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    views = {}
    for phase in ("before", "after"):
        for obj in added:
            obj.hide_render = phase == "before"
        for name in ARCHIVE:
            bpy.data.objects[name].hide_render = phase == "after"
        path = OUT / f"{phase}-portugal-portal.png"
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True, scene=scene.name)
        views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 2
    return views


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def archive_originals():
    for name in ARCHIVE:
        obj = bpy.data.objects[name]
        obj.hide_render = True
        set_layer_hidden(obj, True)


def fingerprints(objects):
    return {obj.name: object_fingerprint(obj) for obj in objects}


def build():
    open_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    original = fingerprints(bpy.data.collections[COLLECTION].all_objects)
    objects = build_portal()
    archive_originals()
    fit = verify_fit()
    assert original == fingerprints(bpy.data.objects[name] for name in original)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    mats = {slot for obj in objects for slot in obj.data.materials}
    photo = EVIDENCE / "lse-property-handbook-2026-p22.jpg"
    notes = EVIDENCE / "source-observations.md"
    sources = [
        (photo, "https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=24", "Portal colour, rounded front and two handrails"),
        (notes, "https://historicengland.org.uk/listing/the-list/list-entry/1235528", "Historic granite, green niche, gold lettering and glazing"),
        (notes, "https://www.accessable.co.uk/london-school-of-economics/access-guides/king-s-chambers", "Two external steps with rails"),
    ]
    write(OUT / "audit.json", {
        "version": 324, "building": "KGS", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": str(COMPONENT.relative_to(ROOT)),
        "componentSha256": sha(COMPONENT), "addedObjects": [obj.name for obj in objects],
        "archivedObjects": list(ARCHIVE), "changedObjects": [],
        "protectedObjectFingerprints": original, "addedFingerprints": fingerprints(objects),
        "replacementMaterialBindings": {},
        "newMaterialGraphs": {slot.name: material_fingerprint(slot) for slot in sorted(mats, key=lambda slot: slot.name)},
        "sourceHashes": {str(path.relative_to(ROOT)): sha(path) for path in (photo, notes)},
        "sources": [{"path": str(path.relative_to(ROOT)), "url": url, "scope": scope} for path, url, scope in sources],
        "fit": fit, "gallerySuggestions": [web_view()],
        "scope": "Refinish the Portugal Street portal, replace the two rectangular exterior steps with curved treads, and attach two curved wall handrails.",
        "limitations": [
            "The 2026 handbook does not date its entrance photo. The paint colour and stone textures are photographic estimates.",
            "The arch and opening sizes, existing pane geometry and external step widths are inherited. Tread curvature and handrail dimensions are approximate.",
            "The pavement mosaic and internal steps are outside this exterior component.",
        ],
    })
    print("KGS324_COMPONENT", fit, flush=True)


def review():
    audit = read(OUT / "audit.json")
    assert sha(COMPONENT) == audit["componentSha256"]
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    open_baseline()
    with bpy.data.libraries.load(str(COMPONENT), link=False) as (available, loaded):
        assert set(available.objects) == set(audit["addedObjects"])
        loaded.objects = audit["addedObjects"]
    for obj in loaded.objects:
        install(obj)
    archive_originals()
    assert fingerprints(loaded.objects) == audit["addedFingerprints"]
    assert fingerprints(bpy.data.objects[name] for name in audit["protectedObjectFingerprints"]) == audit["protectedObjectFingerprints"]
    assert all(material_fingerprint(bpy.data.materials[name]) == digest for name, digest in audit["newMaterialGraphs"].items())
    assert verify_fit() == audit["fit"]
    write(OUT / "fresh-process-verification.json", {
        "status": "passed-kgs-portal-reopen", "freshBlenderProcess": True, "baselineSha256": BASE_SHA,
        "componentSha256": sha(COMPONENT), "fit": audit["fit"], "views": render_comparison(loaded.objects),
    })
    print("KGS324_PORTAL_REOPENED", flush=True)


if __name__ == "__main__":
    build()

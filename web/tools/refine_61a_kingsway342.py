"""Fit the existing Kingsway shopfront elevation to 61 Aldwych's street shell."""

from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import geometry_policy_name, integrate, object_fingerprint, set_layer_hidden, update_scene
from refine_51l_lincoln_fanlights320 import face_signatures
from refine_cow_exterior255 import components
from refine_plaza_cafe335 import render_views
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "result/blender/v341-verified/LSE_campus_detailed_v341.blend"
BASE_SHA = "4a55be4ce1845e42919da61815cc1bec7069beb1dba41bf7a7ebf0b05caf38c9"
BASE_PROOF = BASE.parent / "stage341"
NATIVE = BASE.parent.with_name("v342-verified")
OUTPUT = NATIVE / "stage342"
DESTINATION = NATIVE / "LSE_campus_detailed_v342.blend"
COMPONENT = OUTPUT / "kingsway/component.blend"
AUDIT = COMPONENT.with_name("audit.json")
COLLECTION = "61A_EXTERIOR"
PREFIX = "ALD342_"
EVIDENCE = ROOT / "data/collections/aldwych-boundary243/download-manifest.json"

# Endpoints of the uninterrupted, eleven-bay section in the accepted shell.
ORIGIN = Vector((-63.50677, -89.87605, 0))
END = Vector((-49.67873, -124.06582, 0))
LENGTH = (END - ORIGIN).length
RIGHT = (END - ORIGIN).normalized()
OUTWARD = Vector((RIGHT.y, -RIGHT.x, 0))
UP = Vector((0, 0, 1))
UPPER_LIMIT = 7.8

# Horizontal stations from existing elevation 7341-WMA-XX-XX-DR-A-2000 P01.
# Raster coordinates refer to a 3200px-wide rendering of the vector sheet.
# Ground follows the accepted walkway height and the drawing is fitted between
# native corner controls. These are representation dimensions.
SHEET_START, SHEET_END = 1200, 2758
SHOP_BAYS = (
    ((1236, 1348, 1476, 1586), (1241, 1348, 1476, 1581)),
    ((1830, 1938, 2064, 2175), (1835, 1939, 2064, 2171)),
    ((2366, 2476, 2604, 2717), (2372, 2476, 2604, 2712)),
)
DOORS = ((1665, 1750), (2231, 2317))
GLASS_DEPTH = -.142
INNER_DEPTH = -1.15

REPLACED_BATCHES = (
    "61A_D5_cornice_trim",
    "ALD222_backed_fourth_sixth_glazing",
    *(f"61A_NEXT_retained_{role}" for role in (
        "window_piers_stone", "sill_wall_stone", "head_wall_stone",
        "window_jamb_bronze", "window_transom_bronze", "window_mullion_bronze",
        "projecting_sill_trim", "V16_glazing_seal", "V16_reveal_bead",
        "V16_metal_sill_channel", "V16_sill_drain_slot", "V17_folded_jamb_return",
        "V17_cap_shadow_joint", "V17_head_flashing", "V17_flashing_downstand",
        "V17_sill_front_fascia", "belt64_clipped_stone_joint_shadow",
    )),
)
FINISHES = {
    "stone": "61A_NEXT_61A_stone",
    "cut_stone": "61A_trim",
    "bronze": "ALD302_dark_bronze_joinery",
    "glass": "ALD302_clear_neutral_glazing",
    "room_returns": "61A_trim",
    "shadowed_infill": "ALD222_structure",
}


def world(x, depth, height):
    return ORIGIN + RIGHT * x + OUTWARD * depth + UP * height


def station(value):
    return LENGTH * (value - SHEET_START) / (SHEET_END - SHEET_START)


def strip_old_shopfront():
    archived, retained = [], []
    removed_faces = 0
    for source_name in REPLACED_BATCHES:
        source = bpy.data.objects[source_name]
        cuts = set()
        transform = source.matrix_world
        for indices in components(source):
            points = [transform @ source.data.vertices[index].co - ORIGIN for index in indices]
            along = [point.dot(RIGHT) for point in points]
            depth = [point.dot(OUTWARD) for point in points]
            if (
                -.071 <= min(along) and max(along) <= LENGTH + .071
                and -.80 <= min(depth) and max(depth) <= .90
                and min(point.z for point in points) >= -.03
                and max(point.z for point in points) <= UPPER_LIMIT + .012
            ):
                cuts.update(indices)
        if not cuts:
            continue
        copy = source.copy()
        copy.data = source.data.copy()
        copy.name = copy.data.name = PREFIX + source_name.removeprefix("61A_NEXT_")
        copy["originalObject"] = source_name
        copy["webGeometrySource"] = geometry_policy_name(source)
        mesh = bmesh.new()
        mesh.from_mesh(copy.data)
        mesh.verts.ensure_lookup_table()
        vertices = [mesh.verts[index] for index in cuts]
        expected = face_signatures(mesh, set(vertices))
        before = len(mesh.faces)
        bmesh.ops.delete(mesh, geom=vertices, context="VERTS")
        assert expected == face_signatures(mesh) and mesh.faces, source_name
        removed_faces += before - len(mesh.faces)
        mesh.to_mesh(copy.data)
        mesh.free()
        bpy.data.collections[COLLECTION].objects.link(copy)
        retained.append(copy)
        archived.append(source_name)
        source.hide_render = True
        set_layer_hidden(source, True)
    assert {"61A_D5_cornice_trim", "61A_NEXT_retained_projecting_sill_trim",
            "ALD222_backed_fourth_sixth_glazing"} <= set(archived) and removed_faces > 1000
    return retained, archived, removed_faces


class Shopfront:
    def __init__(self):
        self.parts = {}
        self.pane_centres = []
        self.frame_centres = []
        self.fascia_centres = []
        for role, name in FINISHES.items():
            materials[name] = bpy.data.materials[name]
            self.parts[role] = Geometry("61A", f"kingsway342_{role}", name)

    def box(self, role, left, right, back, front, low, high):
        if right - left < .0001 or high - low < .0001:
            return
        outline = ((left, low), (right, low), (right, high), (left, high))
        vertices = [world(x, depth, height) for depth in (front, back) for x, height in outline]
        faces = ((0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0))
        self.parts[role].add(vertices, faces)

    def glazed_grid(self, verticals, horizontals, edge=.052):
        left, right = verticals[0], verticals[-1]
        low, high = horizontals[0], horizontals[-1]
        self.box("bronze", left, right, -.15, -.024, low, low + edge)
        self.box("bronze", left, right, -.15, -.024, high - edge, high)
        for x in verticals:
            a, b = max(left, x - edge / 2), min(right, x + edge / 2)
            self.box("bronze", a, b, -.155, -.022, low + edge, high - edge)
        for x in verticals[1:-1]:
            self.frame_centres.append((x, (low + high) / 2 + .014))
        for x0, x1 in zip(verticals, verticals[1:]):
            for z0, z1 in zip(horizontals, horizontals[1:]):
                self.box("glass", x0 + edge / 2, x1 - edge / 2, GLASS_DEPTH - .021, GLASS_DEPTH,
                         z0 + edge, z1 - edge)
                self.pane_centres.append(((x0 + x1) / 2, (z0 + z1) / 2))
            for z in horizontals[1:-1]:
                self.box("bronze", x0 + edge / 2, x1 - edge / 2, -.149, -.02, z - edge, z + edge)

    def support(self, left, right, low, high):
        self.box("shadowed_infill", left, right, INNER_DEPTH - .1, INNER_DEPTH, low, high)
        self.box("room_returns", left, right, INNER_DEPTH, -.16, low - .05, low)
        self.box("room_returns", left, right, INNER_DEPTH, -.16, high, high + .05)
        self.box("room_returns", left - .06, left, INNER_DEPTH, -.027, low, high)
        self.box("room_returns", right, right + .06, INNER_DEPTH, -.027, low, high)

    def shop_bay(self, lower, upper):
        lower, upper = (tuple(station(x) for x in row) for row in (lower, upper))
        left, right = lower[0], lower[-1]
        top_left, top_right = upper[0], upper[-1]
        self.glazed_grid(lower, (.18, .95, 2.67, 3.63))
        grouped = [upper[0]]
        for a, b in zip(upper, upper[1:]):
            grouped += [a + .22 * (b - a), a + .62 * (b - a), b]
        self.glazed_grid(tuple(grouped), (4.69, 6.71), .061)
        self.support(left, right, .18, 3.63)
        self.support(top_left, top_right, 4.69, 6.71)
        self.box("stone", left, right, -.46, .016, 0, .18)
        self.box("cut_stone", left - .027, right + .027, -.35, .092, .122, .18)
        self.box("stone", left, right, -.46, -.011, 3.63, 4.69)
        fascia_left, fascia_right = left - .03, right + .03
        self.box("bronze", fascia_left, fascia_right, -.012, .081, 3.68, 4.34)
        self.box("bronze", fascia_left - .041, fascia_right + .041, -.022, .145, 4.34, 4.48)
        self.box("cut_stone", top_left - .024, top_right + .024, -.145, .064, 4.50, 4.69)
        self.box("cut_stone", top_left - .042, top_right + .042, -.27, .051, 6.71, 6.8)
        self.box("stone", top_left, top_right, -.46, .012, 6.8, UPPER_LIMIT)
        self.fascia_centres.append(((left + right) / 2, 4.0))

    def doorway(self, limits):
        left, right = (station(x) for x in limits)
        mid = (left + right) / 2
        self.glazed_grid((left, mid, right), (.056, .84, 1.77, 2.96, 3.61))
        self.glazed_grid((left, mid, right), (4.75, 6.77))
        self.support(left, right, .056, 3.61)
        self.support(left, right, 4.75, 6.77)
        self.box("cut_stone", left - .033, right + .033, -.39, .115, 0, .056)
        self.box("stone", left, right, -.38, .015, 3.61, 4.75)
        self.box("cut_stone", left - .07, right + .07, -.12, .21, 3.93, 4.40)
        self.box("cut_stone", left - .11, right + .11, -.12, .27, 4.40, 4.53)
        self.box("cut_stone", left - .035, right + .035, -.24, .078, 4.53, 4.75)
        self.box("stone", left, right, -.45, .012, 6.77, UPPER_LIMIT)

    def masonry(self):
        lower_spans = (*[lower for lower, _ in SHOP_BAYS], *DOORS)
        upper_spans = (*[upper for _, upper in SHOP_BAYS], *DOORS)
        opening_bands = (
            (0, 4.69, lower_spans),
            (4.69, UPPER_LIMIT, upper_spans),
        )
        # Lower masonry only fills piers. Shop sills and door thresholds have
        # their own heights and sit on the accepted ground.
        for low, high, spans in opening_bands:
            cursor = 0
            for opening in sorted(spans):
                left, right = station(opening[0]), station(opening[-1])
                self.box("stone", cursor, left, -.46, .004, low, high)
                cursor = right
            self.box("stone", cursor, LENGTH, -.46, .004, low, high)

    def finish(self):
        new_objects = []
        for role, batch in self.parts.items():
            obj = batch.finish()
            obj.name = obj.data.name = PREFIX + role
            # The original panels have largely square extruded edges. Keep a
            # single closed mesh per finish and no tiny extra bevel triangles.
            obj.modifiers.clear()
            new_objects.append(obj)
        return new_objects


def authored_shopfront():
    shopfront = Shopfront()
    for lower, upper in SHOP_BAYS:
        shopfront.shop_bay(lower, upper)
    for limits in DOORS:
        shopfront.doorway(limits)
    shopfront.masonry()
    return shopfront


def verify_fit():
    model = authored_shopfront()
    scene = bpy.data.scenes["00_CAMPUS_COMPLETE"]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    visible = [obj for obj in bpy.data.collections[COLLECTION].all_objects
               if obj.type == "MESH" and obj.data.polygons and not obj.hide_render]
    trees = [(obj.name, ray_tree(obj)) for obj in visible]

    def hit(trees, x, height, depth=.9):
        origin = world(x, depth, height)
        hits = [(distance, name, normal) for name, tree in trees
                for _, normal, _, distance in (tree.ray_cast(origin, -OUTWARD, 3.0),)
                if distance is not None]
        return min(hits, key=lambda value: value[0])

    glass = bpy.data.objects[PREFIX + "glass"]
    mesh = bmesh.new()
    mesh.from_mesh(glass.data)
    assert all(edge.is_manifold and edge.is_contiguous for edge in mesh.edges)
    assert mesh.calc_volume(signed=True) > 0
    mesh.free()
    opaque = [(name, tree) for name, tree in trees if name != glass.name]
    for x, z in model.pane_centres:
        distance, name, normal = hit(trees, x, z)
        assert name == glass.name and normal.dot(OUTWARD) > .999, (x, z, name)
        assert abs(distance - (.9 - GLASS_DEPTH)) < .00007
        distance, name, _ = hit(opaque, x, z)
        assert name == PREFIX + "shadowed_infill" and abs(distance - (.9 - INNER_DEPTH)) < .00007
    for x, z in (*model.fascia_centres, *model.frame_centres):
        assert hit(trees, x, z)[1] == PREFIX + "bronze", (x, z, hit(trees, x, z))
    trim_probes = 0
    for index in range(1, 45):
        x = LENGTH * index / 45
        for height in (.10, 4.19, 4.78):
            distance, name, _ = hit(trees, x, height)
            assert distance > .61 and name.startswith(PREFIX), (x, height, distance, name)
            trim_probes += 1
    retained = [obj for obj in visible if obj.name.startswith(PREFIX) and obj.get("originalObject")]
    removed_faces = sum(len(bpy.data.objects[obj["originalObject"]].data.polygons) - len(obj.data.polygons)
                        for obj in retained)
    added_faces = sum(len(bpy.data.objects[PREFIX + role].data.polygons) for role in FINISHES)
    assert added_faces < removed_faces, (added_faces, removed_faces)
    return {
        "streetSpanM": round(LENGTH, 3), "shopfrontBays": 3, "doorways": 2,
        "clearGlazingSightlines": len(model.pane_centres), "joineryProbes": len(model.frame_centres),
        "fasciaProbes": len(model.fascia_centres), "visibleGlazingBacksetM": -GLASS_DEPTH,
        "clearedOldTrimSightlines": trim_probes,
        "addedTextureImages": 0, "replacedFaces": removed_faces, "newFaces": added_faces,
    }


def gallery_views():
    def pose(name, label, target_x, depth, view_x, height, fov):
        def web(point):
            return [round(point.x, 5), round(point.z, 5), round(-point.y, 5)]
        return {"code": "61A", "name": name, "label": label, "view": {
            "position": web(world(view_x, depth, height)),
            "target": web(world(target_x, -.05, 3.8)), "fov": fov,
        }}
    return [
        pose("61a-kingsway-shopfronts", "Kingsway三组橱窗与石门廊", LENGTH / 2, 36, LENGTH / 2 + 4.0, 18.5, 48),
        pose("61a-kingsway-shopfront-detail", "青铜窗框与内收玻璃", station(2157), 8.3, station(2272), 3.6, 52),
    ]


def build():
    assert sha(BASE) == BASE_SHA and not DESTINATION.exists() and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    retained, archived, removed_faces = strip_old_shopfront()
    shopfront = authored_shopfront()
    created = shopfront.finish()
    owned = retained + created
    for obj in owned:
        obj["destinationCollection"] = COLLECTION
        obj["buildingCode"] = "61A"
    update_scene()
    fit = verify_fit()
    assert fit["replacedFaces"] == removed_faces
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(owned), fake_user=True, compress=True)
    references = [
        entry for entry in read(EVIDENCE)["sources"]
        if entry["label"] in ("EXISTING_KINGSWAY_ELEVATION", "PHOTO_1", "PHOTO_2")
    ]
    assert len(references) == 3 and all(sha(ROOT / ref["file"]) == ref["sha256"] for ref in references)
    script = Path(__file__).resolve()
    write(AUDIT, {
        "version": 342, "building": "61A", "destinationCollection": COLLECTION,
        "baselineSha256": BASE_SHA, "componentPath": COMPONENT.relative_to(ROOT).as_posix(),
        "componentSha256": sha(COMPONENT), "archivedObjects": archived, "changedObjects": [],
        "addedObjects": [obj.name for obj in owned],
        "addedFingerprints": {obj.name: object_fingerprint(obj) for obj in owned},
        "replacementMaterialBindings": {obj.name: list(obj.data.materials.keys()) for obj in owned},
        "reusedMaterialGraphs": {mat.name: material_fingerprint(mat) for obj in owned for mat in obj.data.materials},
        "sourceHashes": {ref["file"]: ref["sha256"] for ref in references} | {script.relative_to(ROOT).as_posix(): sha(script)},
        "sources": references, "fit": fit, "gallerySuggestions": gallery_views(),
        "scope": "Three groups of triple shop windows and two narrow doorways on the existing Kingsway frontage.",
        "limitations": [
            "The September 2025 drawing was fitted to the accepted 36.9 m model segment. Dimensions and hidden depths are estimates.",
            "The old shop trade dress and the current tenant fit-out are omitted.",
            "The street elevation study preserves the corner and the adjacent envelope registration.",
        ],
    })
    print("KINGSWAY342_FIT", fit, flush=True)


def accepted():
    audit = read(AUDIT)
    assert audit["baselineSha256"] == BASE_SHA and audit["componentSha256"] == sha(COMPONENT)
    assert all(sha(ROOT / path) == digest for path, digest in audit["sourceHashes"].items())
    previous = read(BASE_PROOF / "building-refinement.json")
    proof = read(BASE_PROOF / "independent-verification.json")
    assert previous["sourceModelSha256"] == proof["sourceModelSha256"] == BASE_SHA
    rooms = previous["retainedIndependentRooms"] + previous["independentRooms"]
    assert {room["collection"] for room in rooms} == proof["retainedIndependentRooms"].keys() | proof["newIndependentRooms"].keys()
    return audit, previous, rooms


def integrate_campus():
    audit, previous, rooms = accepted()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF, version=342,
              reports=[("61A", AUDIT.relative_to(ROOT).as_posix(), COLLECTION)], scope=audit["scope"])
    record = read(OUTPUT / "building-refinement.json")
    for key in ("libraryNativeViewRouting", "librarySourceArchiveScene"):
        record[key] = previous[key]
    record["retainedIndependentRooms"] = rooms
    write(OUTPUT / "building-refinement.json", record)


def verify_campus():
    audit, _, rooms = accepted()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT,
                             [("61A", SimpleNamespace(verify_fit=verify_fit), None)], {"61A": audit},
                             protected_independent_rooms=rooms)
    scene = bpy.context.scene
    light_data = bpy.data.lights.new("Kingsway review sunlight", "SUN")
    light = bpy.data.objects.new(light_data.name, light_data)
    scene.collection.objects.link(light)
    light_data.energy, light_data.angle = 1.25, .28
    light.rotation_euler = (-OUTWARD + .24 * RIGHT - UP).to_track_quat("-Z", "Y").to_euler()
    try:
        images = render_views(scene, audit["gallerySuggestions"][1:], OUTPUT)
    finally:
        bpy.data.objects.remove(light, do_unlink=True)
        bpy.data.lights.remove(light_data)
    write(OUTPUT / "native-renders.json", {"sourceModelSha256": sha(DESTINATION), "views": images})


if __name__ == "__main__":
    build()
    integrate_campus()

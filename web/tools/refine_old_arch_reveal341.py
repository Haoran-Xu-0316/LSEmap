"""Fit the stepped Houghton Street stone reveal around the installed fanlight."""

from math import atan2, cos, hypot, sin
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import geometry_policy_name, integrate, object_fingerprint, set_layer_hidden, update_scene
from refine_old_fanlight289 import PANE, pane_outline
from refine_plaza_cafe335 import render_views
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v340-verified/LSE_campus_detailed_v340.blend'
BASE_SHA = '756bd3ab3239b6331498a91bc783211fdc015c61ff1c7aa8196c6d62d53b32ef'
BASE_PROOF = BASE.parent / 'stage340'
NATIVE = BASE.parent.with_name('v341-verified')
OUTPUT = NATIVE / 'stage341'
DESTINATION = NATIVE / 'LSE_campus_detailed_v341.blend'
COMPONENT = OUTPUT / 'old/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
OWNER = 'OLD_EXTERIOR'
ARCH = 'OLD313_finish_OLD_V112_entry_V103_curved_limestone_arch'
JOINT = 'OLD_V112_entry_D5_arch69_joint'
MATERIALS = (
    (ARCH, 'OLD_V103_curved_limestone_arch', 'OLD341_Houghton_moulded_stone_reveal', 0.0),
    (JOINT, 'OLD_D5_arch69_joint', 'OLD341_Houghton_recessed_radial_joints', .014),
)
UP = Vector((0, 0, 1))
SPRING = 4.8
OLD_PROFILE = tuple((2.9 + 1.3 * row / 12, -.63 + .85 * (row / 12) ** .65) for row in range(13))
# The first stone arris sits behind the existing silver bead. A small fillet and
# two stepped bands ease into the broad reveal without moving the outer stones.
NEW_PROFILE = (
    (2.902, -.027), (2.929, -.027), (2.936, .013), (2.969, .024), (2.999, .026),
    (3.046, .043), (3.098, .068), (3.143, .074), (3.161, .096), (3.212, .108),
    (3.465, .125), (3.815, .148), (4.2, .1736),
)
PHOTO_ROOT = 'data/collections/campus-photo-evidence-2026/'
SOURCES = (
    (PHOTO_ROOT + 'old-final-sale-2026-03-05.jpg',
     'https://commons.wikimedia.org/wiki/File:Final_Sale,_Old_Building,_LSE_2026-03-05.jpg', '2026-03-05'),
    (PHOTO_ROOT + 'old-houghton-2026-09-21-2848860537-preview.jpg',
     'https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-female-2848860537', '2026-09-21'),
    ('data/collections/old-exterior-2026/user-references/houghton-arch-masonry.png', None, None),
)


class ArchRegistration:
    """Transfer the source masonry's radial coordinates to the current entrance."""

    def __init__(self):
        frame = read(ROOT / 'result/blender/stage52/old-houghton-audit.json')
        self.origin, self.right, self.outward = (Vector(frame[key]) for key in ('origin', 'right', 'outward'))
        self.pane_right, self.pane_normal, self.pane_depth, self.outline = pane_outline()
        self.matrix = self.fit()

    def fit(self):
        pairs = []
        for source, reference, _, _ in MATERIALS:
            old, new = (bpy.data.objects[name] for name in (reference, source))
            pairs.extend((tuple(old.matrix_world @ a.co) + (1,), tuple(new.matrix_world @ b.co))
                         for a, b in zip(old.data.vertices, new.data.vertices, strict=True))
        reference, registered = (np.array(values) for values in zip(*pairs, strict=True))
        matrix = np.linalg.lstsq(reference, registered, rcond=None)[0]
        assert np.max(np.abs(reference @ matrix - registered)) < .00005
        return matrix

    def radial_corner(self, point, mortar_recess):
        offset = point - self.origin
        x, height = offset.dot(self.right), offset.z - SPRING
        radius = hypot(x, height)
        row = round((radius - 2.9) * 12 / 1.3)
        if not 0 <= row < len(OLD_PROFILE):
            return None
        expected_radius, expected_depth = OLD_PROFILE[row]
        if abs(radius - expected_radius) > .00006 or abs(offset.dot(self.outward) - expected_depth + mortar_recess) > .00006:
            return None
        return row, atan2(height, x)

    def transform(self, radius, angle, depth):
        original = self.origin + self.right * (radius * cos(angle)) + self.outward * depth + UP * (SPRING + radius * sin(angle))
        return Vector(np.array((*original, 1)) @ self.matrix)

    def corner(self, row, angle, mortar_recess):
        radius, depth = NEW_PROFILE[row]
        outer = self.transform(4.2, angle, .22)
        if row == len(NEW_PROFILE) - 1:
            return self.transform(radius, angle, .22 - mortar_recess)
        offset = outer.dot(self.pane_normal) - self.pane_depth - NEW_PROFILE[-1][1]
        depth += offset * (radius - NEW_PROFILE[0][0]) / (NEW_PROFILE[-1][0] - NEW_PROFILE[0][0])
        point = self.transform(radius, angle, .22)
        return point + self.pane_normal * (self.pane_depth + depth - mortar_recess - point.dot(self.pane_normal))


def curve(registration, reference, recess):
    corners = {vertex.index: registration.radial_corner(reference.matrix_world @ vertex.co, recess)
               for vertex in reference.data.vertices}
    faces = [face.index for face in reference.data.polygons
             if len(face.vertices) == 4 and all(corners[index] is not None for index in face.vertices)
             and len({corners[index][0] for index in face.vertices}) == 2]
    assert len(faces) == 240
    return corners, faces


def replace_profile(source_name, reference_name, replacement_name, mortar_recess, registration):
    source, reference = (bpy.data.objects[name] for name in (source_name, reference_name))
    corners, faces = curve(registration, reference, mortar_recess)
    replacement = source.copy()
    replacement.data = source.data.copy()
    replacement.name = replacement.data.name = replacement_name
    replacement['originalObject'] = source_name
    replacement['buildingCode'] = 'OLD'
    replacement['destinationCollection'] = OWNER
    replacement['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[OWNER].objects.link(replacement)
    mesh = replacement.data
    normals = [normal.vector.copy() for normal in source.data.corner_normals]
    world_to_object = replacement.matrix_world.inverted()
    normal_to_object = replacement.matrix_world.to_3x3().transposed()
    for index in faces:
        face = mesh.polygons[index]
        rows = sorted({corners[vertex][0] for vertex in face.vertices})
        for vertex, loop in zip(face.vertices, face.loop_indices, strict=True):
            row, angle = corners[vertex]
            point = registration.corner(row, angle, mortar_recess)
            if row != len(NEW_PROFILE) - 1:
                mesh.vertices[vertex].co = world_to_object @ point
            else:
                assert (replacement.matrix_world @ mesh.vertices[vertex].co - point).length < .00009
            tangent = registration.corner(row, angle + .0002, mortar_recess) - registration.corner(row, angle - .0002, mortar_recess)
            across = registration.corner(rows[1], angle, mortar_recess) - registration.corner(rows[0], angle, mortar_recess)
            normal = tangent.cross(across).normalized()
            if normal.dot(registration.pane_normal) < 0:
                normal.negate()
            normals[loop] = normal_to_object @ normal
    mesh.update()
    mesh.normals_split_custom_set(normals)
    return replacement


def tree(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ vertex.co for vertex in obj.data.vertices],
                                [tuple(face.vertices) for face in obj.data.polygons])


def verify_fit():
    registration = ArchRegistration()
    triangles, changed_faces, samples = 0, 0, 0
    for source, reference, replacement, recess in MATERIALS:
        old, new = (bpy.data.objects[name] for name in (source, replacement))
        corners, faces = curve(registration, bpy.data.objects[reference], recess)
        vertices = {vertex for index in faces for vertex in old.data.polygons[index].vertices
                    if corners[vertex][0] != len(NEW_PROFILE) - 1}
        assert old.hide_render and not new.hide_render and new.matrix_world == old.matrix_world
        assert list(new.data.materials.keys()) == list(old.data.materials.keys())
        for original, edited in zip(old.data.vertices, new.data.vertices, strict=True):
            if original.index in vertices:
                row, angle = corners[original.index]
                assert (new.matrix_world @ edited.co - registration.corner(row, angle, recess)).length < .00008
            else:
                assert edited.co == original.co
        for original, edited in zip(old.data.polygons, new.data.polygons, strict=True):
            assert original.vertices[:] == edited.vertices[:] and original.material_index == edited.material_index
            assert edited.area > .0000001
        old.data.calc_loop_triangles()
        new.data.calc_loop_triangles()
        assert len(old.data.loop_triangles) == len(new.data.loop_triangles)
        triangles += len(new.data.loop_triangles)
        changed_faces += len(faces)
        surface = tree(new)
        for index in faces:
            face = new.data.polygons[index]
            a, b, c, d = [new.matrix_world @ new.data.vertices[i].co for i in face.vertices]
            midpoint = (a + c) / 2
            if face.area < .000006:
                continue
            hit = surface.ray_cast(midpoint + registration.pane_normal * .055, -registration.pane_normal, .09)[0]
            assert hit is not None and (hit - midpoint).length < .002
            samples += 1

    stone = tree(bpy.data.objects[MATERIALS[0][2]])
    mortar = tree(bpy.data.objects[MATERIALS[1][2]])
    # Keep the clear viewing surface and steel bead in front of the stone at the
    # aperture. Probe inside the real convex pane outline, including its crown.
    centre = sum(registration.outline, Vector((0, 0))) / len(registration.outline)
    clear = 0
    for edge in registration.outline:
        for fraction in (.38, .70, .975):
            p = centre.lerp(edge, fraction)
            point = registration.pane_right * p.x + UP * p.y
            point += registration.pane_normal * (registration.pane_depth - point.dot(registration.pane_normal))
            for surface in (stone, mortar):
                assert surface.ray_cast(point + registration.pane_normal * .5, -registration.pane_normal, .51)[0] is None
            clear += 1
    return {'reprofiledFaces':changed_faces, 'retainedTriangleCount':triangles,
            'stoneAndJointSightlines':samples, 'clearGlassSightlines':clear, 'addedTextures':0}


def review_views():
    right, outward, depth, outline = pane_outline()
    centre = (min(p.x for p in outline) + max(p.x for p in outline)) / 2
    focus = right * centre + outward * depth + UP * 6.45
    eye = focus + outward * 8.25 + right * 2.05 - UP * 2.48
    to_view = lambda point: [round(point.x, 6), round(point.z, 6), round(-point.y, 6)]
    return [{'code':'OLD', 'name':'old-houghton-stone-reveal', 'label':'拱窗石材收口与金属边框',
             'view':{'position':to_view(eye), 'target':to_view(focus), 'fov':43}}]


def build():
    assert sha(BASE) == BASE_SHA and not DESTINATION.exists() and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    registration = ArchRegistration()
    created = [replace_profile(*record, registration) for record in MATERIALS]
    archived = [source for source, _, _, _ in MATERIALS]
    for name in archived:
        obj = bpy.data.objects[name]
        assert not obj.hide_render
        obj.hide_render = True
        set_layer_hidden(obj, True)
    update_scene()
    fit = verify_fit()
    COMPONENT.parent.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(created), fake_user=True, compress=True)
    references = [{'path':path, 'url':url, 'captureDate':day, 'sha256':sha(ROOT / path)} for path, url, day in SOURCES]
    script = Path(__file__).resolve()
    write(AUDIT, {
        'version':341, 'building':'OLD', 'destinationCollection':OWNER,
        'baselineSha256':BASE_SHA, 'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
        'componentSha256':sha(COMPONENT), 'archivedObjects':archived, 'changedObjects':[],
        'addedObjects':[obj.name for obj in created],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in created},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in created},
        'reusedMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in created for mat in obj.data.materials},
        'sourceHashes':{ref['path']:ref['sha256'] for ref in references} | {script.relative_to(ROOT).as_posix():sha(script)},
        'sources':references, 'fit':fit, 'gallerySuggestions':review_views(),
        'scope':'The stepped stone profile joins the fitted fanlight bead to the retained Houghton arch masonry.',
        'limitations':['The profile and concealed depth are estimated from photographs.'],
    })
    print('OLD341_REVEAL', fit, flush=True)


def accepted():
    audit = read(AUDIT)
    assert audit['baselineSha256'] == BASE_SHA and audit['componentSha256'] == sha(COMPONENT)
    assert all(sha(ROOT / path) == digest for path, digest in audit['sourceHashes'].items())
    previous = read(BASE_PROOF / 'building-refinement.json')
    proof = read(BASE_PROOF / 'independent-verification.json')
    assert previous['sourceModelSha256'] == proof['sourceModelSha256'] == BASE_SHA
    rooms = previous['retainedIndependentRooms'] + previous['independentRooms']
    assert {room['collection'] for room in rooms} == set(proof['retainedIndependentRooms']) | set(proof['newIndependentRooms'])
    return audit, previous, rooms


def integrate_campus():
    audit, previous, rooms = accepted()
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF, version=341,
              reports=[('OLD', AUDIT.relative_to(ROOT).as_posix(), OWNER)], scope=audit['scope'])
    record = read(OUTPUT / 'building-refinement.json')
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene'):
        record[key] = previous[key]
    record['retainedIndependentRooms'] = rooms
    write(OUTPUT / 'building-refinement.json', record)


def verify_campus():
    audit, _, rooms = accepted()
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT,
                             [('OLD', SimpleNamespace(verify_fit=verify_fit), None)], {'OLD':audit},
                             protected_independent_rooms=rooms)
    images = render_views(bpy.context.scene, audit['gallerySuggestions'], OUTPUT)
    write(OUTPUT / 'native-renders.json', {'sourceModelSha256':sha(DESTINATION), 'views':images})


if __name__ == '__main__':
    build()

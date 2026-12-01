"""Match the photographed street glazing while retaining the eight ground openings."""

import sys
from pathlib import Path

import bmesh
import bpy

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_george_iv_frontage304 import GROUND_COUNT, SOURCE, divisions, registered_elevations
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v304-verified/LSE_campus_detailed_v304.blend'
BASE_SHA = 'c79eeabecb35e562fa61dff2c531a9b2497efb8bf06fbd224fd96ec17b5a4551'
OUT = ROOT / 'result/blender/george-iv-glazing305'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'GIV_EXTERIOR'
PANES = {
    'GIV304_pub_glazing': ('GIV305_pub_glazing', (.045, .054, .049)),
    'GIV304_upper_sash_glazing': ('GIV305_upper_sash_glazing', (.152, .168, .155)),
}
SOURCES = {
    str(SOURCE.relative_to(ROOT)),
    'data/collections/george-iv-frontage304/street-corner-september-2025.jpg',
    'data/collections/campus-photo-evidence-2026/mar-george-iv-glazing-2026-09.jpg',
}


def activate():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene


def geometry(mesh):
    return ([tuple(vertex.co) for vertex in mesh.vertices], [tuple(face.vertices) for face in mesh.polygons],
            [tuple(loop.uv) for loop in mesh.uv_layers.active.data])


def verify_fit():
    scene = activate()
    for old, (name, color) in PANES.items():
        original, replacement = bpy.data.objects[old], bpy.data.objects[name]
        assert original.hide_render and not replacement.hide_render
        assert geometry(original.data) == geometry(replacement.data), name
        assert original.matrix_world == replacement.matrix_world
        material = replacement.data.materials[0]
        assert material['webClosedGlazing'] and material['webOpacity'] == original.data.materials[0]['webOpacity']
        assert all(abs(actual - expected) < 1e-6 for actual, expected in zip(material.diffuse_color, color))
        mesh = bmesh.new()
        try:
            mesh.from_mesh(replacement.data)
            assert all(edge.is_manifold and edge.is_contiguous for edge in mesh.edges) and mesh.calc_volume(signed=True) > 0
        finally:
            mesh.free()
    graph = bpy.context.evaluated_depsgraph_get()
    _, elevations, _ = registered_elevations(read(SOURCE))
    for edge, count in zip(elevations, GROUND_COUNT):
        for left, right in divisions(edge, count):
            x = (left + right) / 2 + .185
            hit, _, _, _, obj, _ = scene.ray_cast(graph, edge.world(x, .392, 1.89), -edge.outward, distance=.75)
            assert hit and obj.name == 'GIV305_pub_glazing', (x, obj.name if hit else None)
    return {'geometryPreserved': True, 'closedPaneBatches': len(PANES), 'groundOpeningRays': sum(GROUND_COUNT)}


def build():
    assert sha(BASE) == BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    objects = []
    for old, (name, color) in PANES.items():
        original = bpy.data.objects[old]
        assert not original.hide_render and len(original.data.materials) == 1
        replacement = original.copy()
        replacement.data = original.data.copy()
        replacement.name = replacement.data.name = name
        material = original.data.materials[0].copy()
        material.name = name + '_glass'
        material.diffuse_color = (*color, 1)
        material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = material.diffuse_color
        material['webClosedGlazing'] = True
        replacement.data.materials[0] = material
        replacement['originalObject'] = old
        replacement['webGeometrySource'] = geometry_policy_name(original)
        bpy.data.collections[COLLECTION].objects.link(replacement)
        original.hide_render = True
        original.hide_set(True)
        objects.append(replacement)
    fit = verify_fit()
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT), set(objects), fake_user=True, compress=True)
    write(OUT / 'audit.json', {
        'version': 305, 'building': 'GIV', 'baselineSha256': BASE_SHA, 'destinationCollection': COLLECTION,
        'componentPath': str(COMPONENT.relative_to(ROOT)), 'componentSha256': sha(COMPONENT),
        'sourceHashes': {name: sha(ROOT / name) for name in sorted(SOURCES)},
        'fit': fit, 'addedObjects': [item.name for item in objects], 'changedObjects': [], 'archivedObjects': list(PANES),
        'addedFingerprints': {item.name: object_fingerprint(item) for item in objects},
        'replacementMaterialBindings': {item.name: list(item.data.materials.keys()) for item in objects},
        'newMaterialGraphs': {item.data.materials[0].name: material_fingerprint(item.data.materials[0]) for item in objects},
        'scope': 'Two photographed glazing bands. Colour is visually estimated and the original pane opacity is recorded.',
    })


def review():
    audit = read(OUT / 'audit.json')
    assert sha(BASE) == BASE_SHA and sha(COMPONENT) == audit['componentSha256']
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    activate()
    with bpy.data.libraries.load(str(COMPONENT)) as (source, target):
        assert set(source.objects) == set(audit['addedObjects'])
        target.objects = source.objects
    for obj in target.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        original = bpy.data.objects[obj['originalObject']]
        original.hide_render = True
        original.hide_set(True)
        assert object_fingerprint(obj) == audit['addedFingerprints'][obj.name]
    fit = verify_fit()
    assert fit == audit['fit']
    write(OUT / 'fresh-process-verification.json', {
        'status': 'passed-george-iv-glazing', 'freshBlenderProcess': True, 'baselineSha256': BASE_SHA,
        'componentSha256': audit['componentSha256'], 'fit': fit, 'views': {},
    })
    print('GIV_GLASS305_REOPENED', fit, flush=True)


if __name__ == '__main__':
    build()

"""61 Aldwych. Register the historical lift lobbies to the two accepted atria.

In Blender run build(), then verify() from a fresh process. The geometry is an
architectural study. The 2021 plan and the existing Kingsway frontage take
precedence over any image of the proposed redevelopment.
"""
from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from public_interior_objects import public_interior_objects
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree
from refine_61a_kingsway342 import DOORS, SHOP_BAYS, ORIGIN, RIGHT, station

BASE = ROOT / 'result/blender/v353-verified/LSE_campus_detailed_v353.blend'
BASE_SHA = '7c646f583e479028966e92548586d24d8aed7c48228ed87fa39530bc1b9ea2c3'
NATIVE = BASE.parent.with_name('v354-verified')
MODEL = NATIVE / 'LSE_campus_detailed_v354.blend'
STAGE = NATIVE / 'stage354'
PART = STAGE / 'aldwych/component.blend'
AUDIT = PART.with_name('audit.json')
PLAN = ROOT / 'result/blender/aldwych-registration222/plan-layout.json'
FRONT = ROOT / 'result/blender/v342-verified/stage342/kingsway/audit.json'
PREFIX = 'ALD354_'
STUDY = '61A_PUBLIC_STRUCTURE222_study'
SHELL = '61A_EXTERIOR'
RETURNS = ['ALD222_floor4_atrium_returns', 'ALD222_floor6_atrium_returns']
UP = Vector((0, 0, 1))
# Horizontal stations measured along the diagonal atrium wall, in model metres.
# The pairs on the sixth-floor plan are further apart on the glazed side.
LIFTS = {'4': ((1.37, 4.09), (1.36, 4.00)), '6': ((1.08, 4.42), (1.34, 4.18))}
SCOPE = ('61 Aldwych, Kingsway metalwork and sills. Fourth and sixth floor lift '
         'lobbies drawn from the May 2021 brochure, pages 8 and 9 of the PDF. '
         'The historic sample does not depict the planned redevelopment.')
FINISH = {
    # Linear base colour, roughness and metalness.
    'limestone': ((.73, .69, .61), .52, 0),
    'travertine': ((.52, .385, .275), .41, 0),
    'walnut': ((.245, .111, .053), .46, 0),
    'steel': ((.43, .47, .50), .31, .65),
    'bronze': ((.105, .072, .056), .40, .58),
    'reveal': ((.027, .034, .04), .49, .22),
    'glazing': ((.64, .80, .86), .18, 0),
    'light': ((1., .94, .82), .4, 0),
}


def sources():
    assert sha(PLAN) == '8d8218e0a4630afffa5cdf25f96021594822bec7f8ce68ab77c34871e278bbf5'
    assert sha(FRONT) == 'a4cfdf695dad360617609045491cbae7da6967ea4bf37b3475c0d4ecbd3d1ebd'
    layout = read(PLAN)
    files = {layout['sourcePdf']: layout['sourceSha256']}
    files.update({s['file']: s['sha256'] for s in read(FRONT)['sources'] if s['label'].startswith('PHOTO_')})
    assert len(files) == 3 and all(sha(ROOT / key) == value for key, value in files.items())
    for path in (PLAN, FRONT, Path(__file__).resolve()):
        files[path.relative_to(ROOT).as_posix()] = sha(path)
    return files


def finishes():
    batches = {}
    for key, (rgb, rough, metal) in FINISH.items():
        mat = bpy.data.materials.new(PREFIX + key)
        mat.use_nodes = True
        shader = mat.node_tree.nodes['Principled BSDF'].inputs
        mat.diffuse_color = shader['Base Color'].default_value = (*rgb, 1.)
        shader['Metallic'].default_value = metal
        shader['Roughness'].default_value = rough
        if key == 'glazing':
            shader['Transmission Weight'].default_value = .79
            mat['webClosedGlazing'] = True
            mat['webOpacity'] = .25
        if key == 'light':
            mat['webEmission'] = True
            shader['Emission Color'].default_value = (*rgb, 1.)
            shader['Emission Strength'].default_value = .65
        materials[mat.name] = mat
        batches[key] = Geometry('61A', key, mat.name)
    return batches


class Frame:
    def __init__(self, origin, axis, batches):
        self.origin, self.axis, self.batches = origin, axis.normalized(), batches
        self.left = UP.cross(self.axis)

    def at(self, x, y, z):
        return self.origin + x * self.axis + y * self.left + z * UP

    def box(self, finish, x0, x1, y0, y1, z0, z1):
        assert x1 > x0 and y1 > y0 and z1 > z0
        points = [self.at(x, y, z) for z in (z0, z1)
                  for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
        self.batches[finish].add(points, ((3,2,1,0), (4,5,6,7), (0,1,5,4),
                                          (1,2,6,5), (2,3,7,6), (3,0,4,7)))


class Lobby(Frame):
    def __init__(self, level, batches=None):
        self.floor = level['floor']
        # The sixth-floor lightwell also traces both lift shafts and a riser.
        ring = level['holes'][0]
        i, j = (0, 3) if self.floor == '4' else (1, 4)
        a, b = (Vector((*ring[k], level['z'] + .016)) for k in (i, j))
        self.length = (b-a).length
        assert 7.84 < self.length < 7.89
        super().__init__(a, b-a, batches)
        self.end = self.length - .12
        self.height = level['top'] - self.origin.z

    def camera(self, x, y, tx, ty, fov):
        def browser(point):
            return [round(i, 5) for i in (point.x, point.z, -point.y)]
        return dict(position=browser(self.at(x, y, 1.55)), target=browser(self.at(tx, ty, 1.46)), fov=fov)

    def open_atrium(self):
        """Retain every independent return outside the glazed diagonal."""
        source = bpy.data.objects['ALD222_floor' + self.floor + '_atrium_returns']
        obj = source.copy()
        obj.data = source.data.copy()
        obj.name = obj.data.name = PREFIX + 'returns' + self.floor
        obj['originalObject'] = source.name
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        mesh.verts.ensure_lookup_table()
        cut = []
        # Original plate builder emitted one eight-vertex solid per edge.
        for i in range(0, len(mesh.verts), 8):
            group = [mesh.verts[k] for k in range(i, i+8)]
            points = [source.matrix_world @ v.co - self.origin for v in group]
            if max(abs(p.dot(self.left)) for p in points) < .095:
                assert all(-.03 <= p.dot(self.axis) <= self.length + .03 for p in points)
                cut.extend(group)
        assert len(cut) == (8 if self.floor == '4' else 16), len(cut)
        bmesh.ops.delete(mesh, geom=cut, context='VERTS')
        mesh.to_mesh(obj.data)
        mesh.free()
        bpy.data.collections[SHELL].objects.link(obj)
        return obj

    def lift_bank(self, glazed):
        # Depth is positive into the wall. Glass on the atrium side is backed by
        # recessed steel returns, never by a second coincident sheet.
        plane, sign = (.21, -1) if glazed else (3.61, 1)
        def panel(role, a, b, first, last, low, high):
            back, front = sorted((plane + sign*first, plane + sign*last))
            self.box(role, a, b, back, front, low, high)
        def cladding(a, b):
            count = max(1, round((b-a)/.91))
            for i in range(count):
                left, right = a + (b-a)*i/count, a + (b-a)*(i+1)/count
                panel('glazing' if glazed else 'limestone', left+.009, right-.009,
                      0, .022 if glazed else .106, .083, self.height-.072)
                panel('steel' if glazed else 'reveal', left-.009, left+.009, -.006, .04, .083, self.height-.072)
            panel('reveal', a, b, -.016, .07, .018, .083)
        centres = LIFTS[self.floor][0 if glazed else 1]
        cursor = .12
        for centre in centres:
            left, right = centre-.72, centre+.72
            cladding(cursor, left)
            panel('steel', left, left+.106, -.025, .12, .018, 2.41)
            panel('steel', right-.106, right, -.025, .12, .018, 2.41)
            panel('steel', left, right, -.025, .12, 2.41, 2.66)
            panel('glazing' if glazed else 'limestone', left, right, .006, .048, 2.66, self.height-.072)
            panel('reveal', left+.106, right-.106, .146, .16, .018, 2.41)
            for x0, x1 in ((left+.112, centre-.005), (centre+.005, right-.112)):
                panel('steel', x0, x1, .116, .145, .047, 2.394)
                if glazed:
                    panel('glazing', x0+.037, x1-.037, .089, .114, .124, 2.33)
            panel('steel', left+.106, right-.106, -.06, .14, .018, .047)
            panel('reveal', centre-.093, centre+.093, -.034, -.025, 2.49, 2.58)
            panel('light', centre-.031, centre+.031, -.037, -.034, 2.524, 2.54)
            cursor = right
        cladding(cursor, self.end)
        mid = sum(centres)/2
        panel('bronze', mid-.064, mid+.064, -.033, 0, .084, self.height-.072)
        panel('steel', mid-.041, mid+.041, -.043, -.033, 1.01, 1.22)
        for h in (1.059, 1.162):
            panel('light', mid-.014, mid+.014, -.048, -.043, h, h+.019)

    def screen(self):
        # End screen, central double doors, pull handles and manifestation bands.
        x = self.end
        edges = (.21, 1.08, 1.91, 2.74, 3.61)
        for y in edges:
            self.box('steel', x-.04, x+.042, y-.024, y+.024, .018, self.height-.072)
        for a,b in zip(edges, edges[1:]):
            self.box('glazing', x-.008, x+.011, a+.024, b-.024, .048, self.height-.072)
            self.box('steel', x-.04, x+.042, a+.024, b-.024, .018, .048)
            for z in (.91, 1.5):
                for i in range(7):
                    y = a+(b-a)*(i+.5)/7
                    self.box('bronze', x-.012, x-.008, y-.023, y+.023, z, z+.046)
        for y in (1.822, 1.998):
            self.box('steel', x-.088, x-.069, y-.013, y+.013, .64, 1.67)
            for z in (.69, 1.61):
                self.box('steel', x-.069, x-.008, y-.013, y+.013, z, z+.021)

    def finishes(self):
        # Tiled floor on the existing finish, and longitudinal timber ceiling
        # on a dark substrate beneath the existing soffit.
        h = self.height
        pitch = (self.end-.12)/8
        for i in range(8):
            for j in range(4):
                x, y = .12+i*pitch, .21+j*.85
                self.box('travertine', x+.003, x+pitch-.003, y+.003, y+.847, 0, .018)
        self.box('reveal', .12, self.end, .17, 3.68, h-.072, h)
        for j in range(24):
            y = .21 + j*3.4/24
            if j in (7, 16):
                for x in (.78, 2.35, 3.92, 5.49, 7.06):
                    self.box('light', x-.055, x+.055, y+.024, y+.115, h-.086, h-.072)
            else:
                self.box('walnut', .12, self.end, y+.007, y+.135, h-.106, h-.072)


def kingsway(batches):
    street = Frame(ORIGIN, RIGHT, batches)
    # Two existing-elevation photographs show continuous dark metal bands,
    # a thin sill and layered head mouldings. No tenant signage is inferred.
    for lower, _ in SHOP_BAYS:
        a, b = station(lower[0]), station(lower[-1])
        street.box('bronze', a, b, -.116, -.081, 3.69, 3.758)
        street.box('bronze', a, b, -.164, -.145, 4.37, 4.421)
        street.box('steel', a+.018, b-.018, -.044, .024, .189, .223)
        for x in map(station, lower[1:-1]):
            street.box('bronze', x-.012, x+.012, -.045, .022, .234, 3.57)
    for pair in DOORS:
        a, b = map(station, pair)
        for edge, sign in ((a, -1), (b, 1)):
            left, right = sorted((edge, edge + sign*.78))
            street.box('bronze', left, right, -.018, -.004, 1.25, 1.65)
            street.box('reveal', left, right, -.021, -.004, 1.65, 1.676)
            # Inner return against the existing sides of the door recess.
            street.box('bronze', left, right, -.028, -.004, .004, .164)
        for x in ((a+b)/2-.076, (a+b)/2+.076):
            street.box('bronze', x-.014, x+.014, -.082, -.055, .9, 1.54)
            for z in (.924, 1.498):
                street.box('bronze', x-.012, x+.012, -.055, .142, z, z+.025)


def fit():
    trees = {}
    triangles = 0
    for obj in bpy.data.objects:
        if not obj.name.startswith(PREFIX):
            continue
        mesh = bmesh.new()
        mesh.from_mesh(obj.data)
        assert all(e.is_manifold and e.is_contiguous for e in mesh.edges), obj.name
        if not obj.get('originalObject'):
            assert mesh.calc_volume(signed=True) > 0, obj.name
        triangles += sum(len(face.verts)-2 for face in mesh.faces)
        mesh.free()
        trees[obj.name.removeprefix(PREFIX)] = ray_tree(obj)
    assert 4000 < triangles < 10000, triangles
    report = {}
    for level in read(PLAN)['floors']:
        f = Lobby(level)
        slab = ray_tree(bpy.data.objects['ALD222_floor' + f.floor + '_finish'])
        lid = ray_tree(bpy.data.objects['ALD222_floor' + f.floor + '_ceiling'])
        for x in (.16, 1.23, 3.71, 5.24, f.end-.06):
            for y in (.28, 1.91, 3.54):
                eye = f.at(x, y, 1.54)
                for tree, direction, distance in ((slab, -UP, 1.54), (lid, UP, f.height-1.54)):
                    hit = tree.ray_cast(eye, direction, 2.)
                    assert hit[0] is not None and abs(hit[3]-distance) < .003, (x,y,hit)
        for index, centres in enumerate(LIFTS[f.floor]):
            direction = f.left * (1 if index else -1)
            for x in centres:
                hit = trees['steel'].ray_cast(f.at(x+.19, 1.91, 1.44), direction, 2.)
                assert hit[0] is not None and abs(hit[3]-1.816) < .003, (f.floor,x,hit)
        # No remnants of the old diagonal wall behind the clear atrium panel.
        eye = f.at(6.35, 1.91, 1.32)
        assert trees['glazing'].ray_cast(eye,-f.left,1.9)[0] is not None
        assert trees['returns'+f.floor].ray_cast(eye,-f.left,2.15)[0] is None
        # Full clear centre aisle ending at the glass screen.
        for y in (1.03,1.84,2.91):
            eye = f.at(.32,y,1.52)
            assert trees['glazing'].ray_cast(eye,f.axis,f.end)[0] is not None
            assert all(tree.ray_cast(eye,f.axis,f.end-.5)[0] is None for tree in trees.values())
        report[f.floor] = dict(lifts=4, supports=15, clearAisles=3,
                               eye=f.camera(.37, 1.91, 6.64, 1.91, 69),
                               reverse=f.camera(f.end-.32, 1.92, 1.3, 1.84, 65))
    return dict(floors=report, triangles=triangles, references=len(read(FRONT)['addedObjects']),
                sourcePlan='2021 historical indicative drawing', paneOpacity=.25)


def build():
    assert not MODEL.exists() and sha(BASE) == BASE_SHA
    files = sources()
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()
    shell = bpy.data.collections[SHELL]
    study = bpy.data.collections[STUDY]
    front = read(FRONT)
    existing = front['addedObjects']
    assert len(existing) == 25
    for name in existing:
        obj = shell.objects[name]
        assert not obj.hide_render and name not in study.all_objects
        assert object_fingerprint(obj) == front['addedFingerprints'][name]
    aliases = [shell.objects[n].get('originalObject') for n in existing]
    assert len([n for n in aliases if n and n in study.all_objects and study.all_objects[n].hide_render]) == 19
    batches = finishes()
    parts = []
    for level in read(PLAN)['floors']:
        lobby = Lobby(level, batches)
        parts.append(lobby.open_atrium())
        lobby.lift_bank(True)
        lobby.lift_bank(False)
        lobby.screen()
        lobby.finishes()
    kingsway(batches)
    for key, batch in batches.items():
        obj = batch.finish()
        obj.modifiers.clear()
        obj.name = obj.data.name = PREFIX + key
        parts.append(obj)
    for obj in parts:
        obj['buildingCode'] = '61A'
        obj['scope'] = SCOPE
    update_scene()
    geometry = fit()
    PART.parent.mkdir(exist_ok=True, parents=True)
    bpy.data.libraries.write(str(PART), set(parts), fake_user=True, compress=True)
    write(AUDIT, dict(version=354, building='61A', destinationCollection=SHELL,
        baselineSha256=BASE_SHA, componentPath=PART.relative_to(ROOT).as_posix(),
        componentSha256=sha(PART), addedObjects=[o.name for o in parts],
        archivedObjects=RETURNS, existingExteriorObjects=existing, changedObjects=[],
        addedFingerprints={o.name:object_fingerprint(o) for o in parts},
        replacementMaterialBindings={o.name:list(o.data.materials.keys()) for o in parts},
        newMaterialGraphs={b.material.name:material_fingerprint(b.material) for b in batches.values()},
        sourceHashes=files, fit=geometry, scope=SCOPE,
        limitations=['The timber, doors, stone and lighting reference the 2021 photograph. The photo does not identify a particular floor.',
                     'Finish dimensions and heights are estimates. No lift shaft or unobserved floors are inferred.']))
    print('ALDWYCH_LOBBIES', geometry, flush=True)
    integrate(base=BASE, destination=MODEL, proof=STAGE, baseline_proof=BASE.parent/'stage353',
              reports=[('61A', AUDIT.relative_to(ROOT).as_posix(), SHELL)],
              shared_public_studies={'61A': STUDY}, version=354, scope=SCOPE)
    path = STAGE/'building-refinement.json'
    prior, record = read(BASE.parent/'stage353/building-refinement.json'), read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key] = prior[key]
    write(path, record)


def verify():
    audit = read(AUDIT)
    assert sha(PART) == audit['componentSha256'] and audit['sourceHashes'] == sources()
    prior = read(BASE.parent/'stage353/building-refinement.json')
    verify_model_integration(BASE, BASE_SHA, MODEL, STAGE,
        [('61A', SimpleNamespace(verify_fit=fit), None)], {'61A':audit},
        protected_independent_rooms=prior['retainedIndependentRooms'])
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    assert all(not bpy.data.objects[name].hide_render for name in audit['existingExteriorObjects'])


if __name__ == '__main__':
    build()

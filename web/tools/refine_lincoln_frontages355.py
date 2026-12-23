"""Restore photographed details on three Lincoln's Inn Fields street fronts.

Build in a copy of the v354 authoring tree. Run verify() in a fresh Blender
process before exporting. Dimensions are fitted to the existing openings.
"""
import math
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import Geometry, materials
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, set_layer_hidden, update_scene
from public_interior_objects import public_interior_objects
from refine_cow_exterior255 import components, verify_remainder
from refine_five_lincoln299 import Frontage, SITE
from refine_fifty_lincoln_frontage315 import ORIGIN, RIGHT, OUTWARD
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v354-verified/LSE_campus_detailed_v354.blend'
BASE_SHA = 'b29060cc99fa6b674025cbfec729080e412df9b7c8b331a7b68731d586374bff'
PRIOR = BASE.parent / 'stage354'
NATIVE = BASE.parent.with_name('v355-verified')
MODEL = NATIVE / 'LSE_campus_detailed_v355.blend'
STAGE = NATIVE / 'stage355'
CORNER = ROOT / 'result/blender/stage96/lincolns-rounded-corner-audit.json'
HANDBOOK = ROOT / 'data/collections/cowdray333/property-handbook-2026.pdf'
HANDBOOK_URL = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
ESTATE = 'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate'
UP = Vector((0, 0, 1))
CODES = ('5LF', '50L', '51L')
NOTES = {
    '5LF': 'Five planted boxes, black iron gate, return rail, plinth and five continuous steps.',
    '50L': 'Dark timber threshold and shadow line below the six recessed panels of No. 50.',
    '51L': 'First two upper sashes on Sardinia Street, gauged brick heads with pale keys.',
}
PAGES = {'5LF': 52, '50L': 28, '51L': 29}
BAY_CENTRES = (1.33465, 4.00396)
WINDOW_WIDTH = 1.54822
SILL, HEAD = 4.28667, 6.31333
OLD_BAYS = '51L_D5_round96_D5_threebay92_retained_V20_EXT_retained_D5_'
OLD_ITEMS = {
    '5LF': ('5LF_D5_entry_step_slate', '5LF_D5_railing_pickets_black', '5LF_D5_railing_rails_black'),
    '50L': (),
    '51L': (OLD_BAYS + 'sash_verticals_frame', OLD_BAYS + 'stone_lintels_stone'),
}


class Elevation:
    """Local coordinates are distance along the wall, outward depth and height."""
    def __init__(self, code):
        self.code = code
        if code == '5LF':
            self.row = Frontage()
            self.origin, self.axis, self.normal = self.row.origin, self.row.axis, self.row.outward
        elif code == '50L':
            self.origin, self.axis, self.normal = ORIGIN, RIGHT, OUTWARD
        else:
            controls = [Vector(p) for p in read(CORNER)['controls']]
            self.origin = controls[-1]
            self.axis = (self.origin - controls[-2]).normalized()
            self.normal = UP.cross(self.axis)
        self.angle = math.atan2(self.axis.y, self.axis.x)
        self.groups = {}

    def point(self, x, depth, z):
        return self.origin + x*self.axis + depth*self.normal + z*UP

    def local(self, point):
        v = point - self.origin
        return v.dot(self.axis), v.dot(self.normal), v.z

    def group(self, role, finish):
        materials[finish] = bpy.data.materials[finish]
        g = Geometry(self.code, role, finish)
        g.name = f'{self.code}355_{role}'
        self.groups[role] = g
        return g

    def box(self, g, x0, x1, d0, d1, z0, z1):
        assert x1 > x0 and d1 > d0 and z1 > z0
        g.box(self.point((x0+x1)/2, (d0+d1)/2, (z0+z1)/2), (x1-x0, d1-d0, z1-z0), self.angle)

    def solid(self, g, low, high):
        """Connect matching perimeter rings, oriented toward the high face."""
        count = len(low)
        assert len(high) == count
        points = [self.point(*p) for p in low + high]
        faces = [tuple(reversed(range(count))), tuple(range(count, 2*count))]
        for i in range(count):
            j = (i+1) % count
            faces.append((i, j, j+count, i+count))
        g.add(points, faces)

    def finish(self):
        for g in self.groups.values():
            obj = g.finish()
            obj.modifiers.clear()
            assert not obj.data.validate(verbose=False)
            yield obj


def five_forecourt(wall):
    slate = wall.group('steps', '5LF_slate')
    pale = wall.group('plinth', '5LF_white')
    iron = wall.group('ironwork', '5LF_black')
    # Walk back from the pavement. Keep each original tread level and nosing.
    section = [(.305, .008), (1.775, .008)]
    for i in range(5):
        top = .16 + .17*i
        front = 1.775 - .28*i
        section.extend([(front, top), (.305 if i == 4 else front-.28, top)])
    wall.solid(slate, *[[(x, depth, z) for depth, z in section] for x in (4.9766, 6.4766)])
    wall.box(pale, .285, 4.975, 1.796, 2.004, 0, .303)
    wall.box(pale, .273, 4.986, 1.782, 2.018, .303, .352)
    wall.box(pale, 6.544, 6.920, 1.695, 2.105, 1.88, 1.967)
    # Faceted spear tips and collars share the same metal batch as the rails.
    def upright(x, base, width, height):
        r = width/2
        wall.box(iron, x-r, x+r, 1.9-r, 1.9+r, base, height)
        wall.box(iron, x-1.5*r, x+1.5*r, 1.9-1.5*r, 1.9+1.5*r, height, height+.019)
        def ring(radius, z):
            return [(x+radius, 1.9, z), (x, 1.9+radius, z),
                    (x-radius, 1.9, z), (x, 1.9-radius, z)]
        wall.solid(iron, ring(1.45*r, height+.019), ring(.002, height+.094))

    for x in (.35, 2.60, 4.933, 6.52):
        upright(x, .344 if x < 5 else .01, .053, 1.608)
    for a,b,n in ((.35,2.60,14), (2.60,4.933,15), (4.990,6.463,9)):
        gate = a > 4.95
        for i in range(1, n+1):
            upright(a+(b-a)*i/(n+1), .107 if gate else .349, .018, 1.507)
        for z in ((.122, .41, 1.36) if gate else (.418, 1.36)):
            wall.box(iron, a, b, 1.884, 1.916, z-.014, z+.014)
    for x in (4.99, 6.463):
        wall.box(iron, x-.019, x+.019, 1.88, 1.92, .108, 1.418)
        for z in (.42,1.36):
            wall.box(iron, x-.05, x+.05, 1.868, 1.932, z-.021, z+.021)
    for i in range(8):
        depth = .26+.21*i
        wall.box(iron, 4.936, 4.957, depth-.01, depth+.01, .01, 1.73-.54*depth)
    handrail = [(.17, 1.635), (1.79, .760), (1.79, .80), (.17, 1.675)]
    wall.solid(iron, *[[(x,d,z) for d,z in handrail] for x in (4.928,4.965)])


def window_boxes(wall):
    metal = wall.group('window_boxes', '5LF_black')
    foliage = [wall.group('shaded_leaves', 'CBG323_roof_leaf'),
               wall.group('sunlit_leaves', 'CBG348_leaf_fern')]
    flowers = wall.group('blooms', 'LincolnSquare324_planter_red')
    rng = random.Random(355)

    def cluster(g, x, d, z, r, h):
        # A small irregular crown, with a shared silhouette at both view scales.
        start = rng.random()*math.tau
        points = [wall.point(x, d, z-h), wall.point(x+r*.19, d, z+h)]
        faces = []
        for i in range(5):
            t = start+math.tau*i/5
            points.append(wall.point(x+r*math.cos(t), d+.78*r*math.sin(t), z+h*rng.uniform(-.4,.4)))
            j = 2+(i+1)%5
            faces.extend([(0,j,i+2), (1,i+2,j)])
        g.add(points, faces)

    for row, openings in enumerate((wall.row.ground, wall.row.upper[0])):
        for opening in openings:
            x, z = opening.center, opening.sill+.008
            half = .48 if not row else .338
            lip = z+(.208 if not row else .245)
            wall.box(metal, x-half, x+half, -.03, .208, z, lip)
            wall.box(metal, x-half-.012, x+half+.012, -.036, .224, lip, lip+.025)
            for dx in (-.64*half, .64*half):
                wall.box(metal, x+dx-.025, x+dx+.025, -.02, .17, z-.096, z)
            for i in range(11):
                u = x+half*(i-5)/5.7
                cluster(foliage[i%2], u, .11+rng.uniform(-.045,.051), lip+.063,
                        rng.uniform(.076,.116), rng.uniform(.097,.172))
                if row == 0 and i % 2 == 0:
                    cluster(flowers, u, .161, lip+rng.uniform(.169,.207), .041, .04)


def fifty_threshold(wall):
    # The stone and the old lowest panel begin at 260 and 342 mm respectively.
    timber = wall.group('oak_threshold', '50L_V72_panel')
    shadow = wall.group('door_shadow', '50L_V72_iron')
    wall.box(timber, -.745, .745, -.155, -.073, .260, .317)
    wall.box(shadow, -.745, .745, -.154, -.091, .317, .332)
    for a,b in ((-.745,-.007),(.007,.745)):
        wall.box(timber, a, b, -.153, -.068, .332, .341)


def trim_old_bays(wall, original, name, z):
    # Only retire the two pier-adjacent boxes. Keep the UVs and bevels of all
    # other storeys, including the park side of the curved corner.
    source = bpy.data.objects[original]
    parts = []
    for component in components(source):
        points = [wall.local(source.matrix_world @ source.data.vertices[i].co) for i in component]
        x, depth, height = (sum(axis)/len(points) for axis in zip(*points))
        if abs(height-z)<.001 and abs(depth)<.05 and min(abs(x-c) for c in BAY_CENTRES)<.001:
            parts.append(component)
    assert len(parts) == 2 and all(len(part) == 8 for part in parts)
    deleted = set.union(*parts)
    faces = {f.index for f in source.data.polygons if set(f.vertices) <= deleted}
    assert len(faces) == 12
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = '51L355_' + name
    bpy.data.collections['51L_EXTERIOR'].objects.link(obj)
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    mesh.verts.ensure_lookup_table()
    bmesh.ops.delete(mesh, geom=[mesh.verts[i] for i in sorted(deleted)], context='VERTS')
    mesh.to_mesh(obj.data)
    mesh.free()
    obj.data.update()
    verify_remainder(source, obj, faces)
    return obj


def sardinia_sashes(wall):
    retained = [trim_old_bays(wall, OLD_ITEMS['51L'][0], 'remaining_mullions', 5.30),
                trim_old_bays(wall, OLD_ITEMS['51L'][1], 'remaining_lintels', HEAD+.07)]
    wood = wall.group('sash_bars', 'INFILL_frame.001')
    brick = wall.group('gauged_heads', 'INFILL_red')
    key = wall.group('limestone_keys', 'INFILL_stone.001')
    for x in BAY_CENTRES:
        # Existing centre meeting rails, jambs and all 64 glazing units stay.
        for dx in (-WINDOW_WIDTH/6, WINDOW_WIDTH/6):
            for base in (SILL, 5.30):
                wall.box(wood, x+dx-.014, x+dx+.014, -.041, .041, base+.024, base+.990)
        for z in (4.7933, 5.8067):
            wall.box(wood, x-.757, x+.757, -.048, .048, z-.014, z+.014)

        # Splayed brick heads spring just above the white upper rail.
        for i in range(-4,5):
            rings = []
            for z, step, projection in ((6.339,.181,.066),(6.665,.207,.071)):
                a, b = x+(i-.49)*step, x+(i+.49)*step
                if not i:
                    projection += .069
                    z += .092 if z > 6.5 else -.016
                rings.append([(a,-.008,z),(b,-.008,z),(b,projection,z),(a,projection,z)])
            wall.solid(brick if i else key, *rings)
        wall.box(key, x-.130, x+.130, -.009, .165, 6.757, 6.794)
        wall.box(key, x-.151, x+.151, -.009, .174, 6.794, 6.828)
    return retained


def verify_fit(code):
    wall = Elevation(code)
    building = bpy.data.collections[code+'_EXTERIOR']
    meshes = [obj for obj in building.all_objects if obj.type == 'MESH' and not obj.hide_render and len(obj.data.vertices)]
    trees = {obj.name: BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                            [list(face.vertices) for face in obj.data.polygons])
             for obj in meshes}
    assert set(OLD_ITEMS[code]).isdisjoint(trees)
    probes = []

    def check(x, z, role, depth=1., down=False):
        direction = -UP if down else -wall.normal
        hits = []
        for name,tree in trees.items():
            loc, _, _, distance = tree.ray_cast(wall.point(x,depth,z), direction, 3)
            if loc is not None:
                hits.append((distance, name, loc))
        assert hits, (code, x, z)
        _, name, location = min(hits)
        assert role in name, (code, x, z, role, name)
        probes.append(role)
        return location

    if code == '5LF':
        for opening in wall.row.ground+wall.row.upper[0]:
            check(opening.center, opening.sill+.08, 'window_boxes')
            check(opening.center+.13, opening.sill+.61, 'neutral_sash')
        for i in range(5):
            p = check(wall.row.door.center, 1.22, 'steps', 1.63-.28*i, True)
            assert abs(p.z-(.16+.17*i)) < .0001
        check(5.8,1.36,'ironwork',2.47)
        check(2.0,.18,'plinth',2.47)
        check(5.61,1.94,'panelled_door')
    elif code == '50L':
        for x in (-.657, -.32, .326, .653):
            check(x,.294,'oak_threshold')
            check(x,.324,'door_shadow')
            check(x,.49,'profiled_door_panels')
        check(.25,.7,'continuous_stone_threshold',.14,True)
    else:
        for centre in BAY_CENTRES:
            for column in range(-1,2):
                for row in range(4):
                    check(centre+column*WINDOW_WIDTH/3, SILL+(HEAD-SILL)*(row+.5)/4, 'recessed_glass')
            for x in (centre-WINDOW_WIDTH/6, centre+WINDOW_WIDTH/6):
                check(x,4.59,'sash_bars')
                check(x,5.61,'sash_bars')
            for z in (4.7933,5.8067):
                check(centre,z,'sash_bars')
            check(centre,6.60,'limestone_keys')
            check(centre+.389,6.511,'gauged_heads')
        check(BAY_CENTRES[-1]+2.6693,5.07,'remaining_mullions')
    return {'firstSurfaceProbes':len(probes), 'verifiedRoles':sorted(set(probes))}


def sources(code):
    paths = [Path(__file__).resolve(), HANDBOOK]
    if code=='5LF':
        paths.extend([SITE, ROOT/'data/建筑图片/5LF_5 Lincoln_s Inn Fields/01_建筑实拍/exteriors_lse_estate_012.jpg'])
    elif code=='51L':
        paths.extend([CORNER, ROOT/'data/建筑图片/51L_51 Lincoln_s Inn Fields/01_建筑实拍/exteriors_lse_estate_015.jpg'])
    else:
        paths.append(ROOT/'data/collections/fifty-lincoln-frontage315/handbook-entry-2026.png')
    return {p.relative_to(ROOT).as_posix():sha(p) for p in paths}


def build_component(code):
    folder = STAGE / code.lower()
    folder.mkdir(parents=True, exist_ok=True)
    component = folder/'component.blend'
    collection = code+'_EXTERIOR'
    wall = Elevation(code)
    objects = []
    if code=='5LF':
        five_forecourt(wall)
        window_boxes(wall)
    elif code=='50L':
        fifty_threshold(wall)
    else:
        objects = sardinia_sashes(wall)
    objects.extend(wall.finish())
    for obj in objects:
        obj['buildingCode'] = code
        obj['scope'] = NOTES[code]
    for name in OLD_ITEMS[code]:
        original = bpy.data.objects[name]
        assert not original.hide_render
        original.hide_render = True
        set_layer_hidden(original, True)
    bpy.context.view_layer.update()
    fit = verify_fit(code)
    def triangles(obj):
        return sum(len(f.vertices)-2 for f in obj.data.polygons)
    delta = sum(map(triangles, objects))-sum(triangles(bpy.data.objects[n]) for n in OLD_ITEMS[code])
    assert delta < 2800, (code,delta)
    bpy.data.libraries.write(str(component), set(objects), fake_user=True, compress=True)
    bindings = {obj.name:list(obj.data.materials.keys()) for obj in objects}
    write(folder/'audit.json', dict(version=355, building=code, destinationCollection=collection,
        baselineSha256=BASE_SHA, componentPath=component.relative_to(ROOT).as_posix(),
        componentSha256=sha(component), addedObjects=list(bindings),
        archivedObjects=OLD_ITEMS[code], changedObjects=[], replacementMaterialBindings=bindings,
        addedFingerprints={obj.name:object_fingerprint(obj) for obj in objects},
        reusedMaterialGraphs={m.name:material_fingerprint(m) for obj in objects for m in obj.data.materials},
        sourceHashes=sources(code), sourceUrls=[HANDBOOK_URL+'#page='+str(PAGES[code]), ESTATE],
        scope=NOTES[code], fit=fit, netTriangles=delta,
        limitations='Fitted to existing apertures. Capture dates, dimensions and seasonal planting not confirmed.'))
    print('FRONTAGE',code,delta,fit,flush=True)
    return code, (folder/'audit.json').relative_to(ROOT).as_posix(), collection


def build():
    assert sha(BASE) == BASE_SHA and not MODEL.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    reports = [build_component(code) for code in CODES]
    integrate(base=BASE, destination=MODEL, proof=STAGE, baseline_proof=PRIOR,
              reports=reports, version=355, scope=' '.join(NOTES.values()))
    previous, current = read(PRIOR/'building-refinement.json'), read(STAGE/'building-refinement.json')
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        current[key] = previous[key]
    write(STAGE/'building-refinement.json',current)


def verify():
    audits, tests = {}, []
    for code in CODES:
        audit = read(STAGE/code.lower()/'audit.json')
        assert audit['sourceHashes'] == sources(code)
        assert sha(ROOT/audit['componentPath']) == audit['componentSha256']
        audits[code] = audit
        tests.append((code,SimpleNamespace(verify_fit=lambda c=code:verify_fit(c)),None))
    prior = read(PRIOR/'building-refinement.json')
    verify_model_integration(BASE, BASE_SHA, MODEL, STAGE, tests, audits,
                             protected_independent_rooms=prior['retainedIndependentRooms'])
    result = read(STAGE/'independent-verification.json')
    assert result['roomMembershipsProtected']==65 and not result['roomMembershipsAdded']
    for record in read(ROOT/'web/tools/building-metadata.json')['buildings']:
        if record['interior']:
            public_interior_objects(record)
    print('VERIFIED',sha(MODEL),flush=True)


if __name__ == '__main__':
    build()

"""Rebuild the fifty registered park trees without resurveying the site.

Friends of Lincoln's Inn Fields, tree of the month, 2026
    August, northwest: wide overlapping crowns, clear shade below.
    September, northeast: pale stems, high olive masses over the railings.
    October, northeast: asymmetric forks, taper and a sparse upper outline.

These dated views guide form, not exact size, species or tree-by-tree identity.
Positions and local scale come from the accepted landscape. No image is copied.
"""
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from refine_campus_entrances363 import EntranceEdition, build, verify as verify_edition
from refine_streets230 import components, triangle_signatures

BASE = ROOT / 'result/blender'
PRIOR = BASE / 'v372-verified'
OUTPUT = BASE / 'v373-verified'
CROWNS = 'SITE232_LIF_fifty_continuous_organic_crowns'
TRUNKS = 'SITE345_Plane_trunks_outside_Kingsway'
RETAINED = 'SITE373_Retained_street_stems'
CANOPY = 'SITE373_Lincoln_canopy_and_scaffold_branches'
STEMS = 'SITE373_Lincoln_flared_stems'
UP = Vector((0, 0, 1))
BARK = 4


def horizontal(angle):
    return Vector((cos(angle), sin(angle), 0))


def envelope(obj, indices):
    points = [obj.matrix_world @ obj.data.vertices[i].co for i in indices]
    lo = Vector([min(p[i] for p in points) for i in range(3)])
    hi = Vector([max(p[i] for p in points) for i in range(3)])
    return (lo + hi) * .5, (hi - lo) * .5


def registry():
    source, stems = bpy.data.objects[CROWNS], bpy.data.objects[TRUNKS]
    clusters, shafts = components(source), components(stems)
    assert len(clusters) == 50 and len(shafts) == 166
    stems_by_id = [envelope(stems, indices) for indices in shafts]
    used, trees = set(), []
    for cluster in clusters:
        center, size = envelope(source, cluster)
        def offset(i):
            return (stems_by_id[i][0] - center).xy.length
        i = min(range(len(shafts)), key=offset)
        assert i not in used and offset(i) < .2
        used.add(i)
        axis, radius = stems_by_id[i]
        trees.append((i, axis - radius.z * UP, size.x))
    keep = {v for i, group in enumerate(shafts) if i not in used for v in group}
    return trees, keep


class Batch:
    def __init__(self):
        self.vertices, self.faces, self.slots = [], [], []

    def solid(self, rings, material):
        """Connect counterclockwise rings bottom to top, including both caps."""
        start, sides = len(self.vertices), len(rings[0])
        count = len(self.faces)
        for row, ring in enumerate(rings):
            assert len(ring) == sides
            self.vertices.extend(ring)
            if row:
                lo = start + (row - 1) * sides
                for i in range(sides):
                    a, b = lo + i, lo + (i + 1) % sides
                    self.faces.append((a, b, b + sides, a + sides))
        self.faces.append(tuple(reversed(range(start, start + sides))))
        top = len(self.vertices)
        self.faces.append(tuple(range(top - sides, top)))
        self.slots.extend([material] * (len(self.faces) - count))

    def stem(self, centers, radii, sides, angle):
        rings = []
        for k, (center, radius) in enumerate(zip(centers, radii)):
            axis = (centers[min(k + 1, len(centers)-1)] - centers[max(0, k-1)]).normalized()
            x = axis.cross(horizontal(angle)).normalized()
            y = axis.cross(x)
            rings.append([center + radius * (x*cos(tau*i/sides) + y*sin(tau*i/sides))
                          for i in range(sides)])
        self.solid(rings, BARK)

    def foliage(self, center, reach, depth, height, angle, slot, seed):
        """An oblique, scalloped volume with a flatter shade line and a domed top."""
        rings = []
        u, v = horizontal(angle), horizontal(angle + pi/2)
        for j in range(8):
            lat = pi * ((j + .28) / 7.56 - .5)
            t = sin(lat)
            row = []
            for k in range(11):
                az = tau * k / 11
                ripple = .105*sin(4*az + seed + 2*t) + .08*cos(3*az - 6*t + seed)
                spread = cos(lat) * (1 + ripple) * (1 - .12 * t)
                z = height * (t * (.84 if t < 0 else 1) + .065*cos(lat)*sin(5*az + seed + 4*t))
                row.append(center + u * reach * (cos(az) * spread + t*.13) +
                           v * depth * sin(az) * spread + UP * z)
            rings.append(row)
        self.solid(rings, slot)

    def link(self, name, collection, materials):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        for material in materials:
            mesh.materials.append(material)
        for face, index in zip(mesh.polygons, self.slots, strict=True):
            face.material_index = index
            face.use_smooth = True
        mesh.update()
        assert not mesh.validate()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        return obj

def tree(index, foot, radius, canopy, stems, fence):
    rng = Random(index)
    turn = rng.random() * tau
    # Make sheltered rows quite broad. Keep sight lines across the pavilion
    # and the lower crowns around both short ends of the tennis enclosure.
    near_court = -43 < foot.x < 18 and 103 < foot.y < 157
    central = (foot.xy - Vector((10.37, 184.33))).length < 21
    spread = radius * rng.uniform(1.6, 2.14)
    if near_court or central:
        spread = min(spread, 4.9 if near_court else 6.4)
    height = 5.4 + radius * rng.uniform(2.3, 3.3)
    if near_court or central:
        height *= .89
    girth = .1 + .065 * radius
    lean = horizontal(turn) * rng.uniform(.08, .39)
    # Constrain the base flare and lean using the actual boundary rail.
    rail, _, _, gap = fence.find_nearest(foot + UP * .5)
    if gap < 2 * girth:
        girth = min(girth, (gap - .055) / 1.46)
        lean = Vector((foot.x - rail.x, foot.y - rail.y, 0)).normalized() * lean.length
    fork = foot + UP * rng.uniform(3.15, 4.35) + lean
    stems.stem([foot, foot + UP*.67 + lean*.22, fork],
               [girth*1.46, girth, girth*.87], 6, turn)
    # The crown rises from a central leader and four or five scaffold branches.
    # Alternate the lengths and directions, keeping the final section in leaf.
    arms = rng.choice([4, 5, 5])
    shade = rng.choice([0, 1, 1, 2])
    for k in range(arms + 1):
        direction = turn + tau * k / arms + rng.uniform(-.26, .26)
        radial = horizontal(direction)
        lateral = horizontal(direction + pi/2)
        if k == arms:
            head = foot + radial * spread*.12 + UP*height*.73
            reach, depth, rise = spread*.64, spread*.54, height*.27
            slot = min(3, shade + 1)
        else:
            reach = spread * rng.uniform(.42, .59)
            depth = spread * rng.uniform(.39, .49)
            rise = height * rng.uniform(.19, .28)
            side = spread * rng.uniform(.36, .61)
            z = max(4.45 + rise, height * rng.uniform(.49, .69))
            head = foot + radial*side + UP*z
            slot = max(0, min(3, shade + rng.choice([-1, 0, 0, 1])))
        base = fork.lerp(foot, .015 if k == arms else rng.uniform(.06, .28))
        elbow = base.lerp(head, .41) + radial*rng.uniform(.0, .42) + lateral*rng.uniform(-.51, .51)
        canopy.stem([base, elbow, head], [girth*.65, girth*.44, .065], 5, direction)
        canopy.foliage(head, reach, depth, rise, direction, slot, turn + 5*k)


def retain_streets(source, keep, collection):
    remainder = source.copy()
    mesh = source.data.copy()
    remainder.data = mesh
    remainder.name = mesh.name = RETAINED
    parts = bmesh.new()
    parts.from_mesh(mesh)
    parts.verts.index_update()
    bmesh.ops.delete(parts, geom=[v for v in parts.verts if v.index not in keep], context='VERTS')
    parts.to_mesh(mesh)
    parts.free()
    mesh.update()
    collection.objects.link(remainder)
    return remainder


def surface(obj):
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in obj.data.vertices],
                                [tuple(face.vertices) for face in obj.data.loop_triangles],
                                all_triangles=True)


class Park:
    code = 'LANDSCAPE'
    public_study = None
    archive = (CROWNS, TRUNKS)
    evidence = {}
    references = [
        'https://flif.org/2026/08/30/tree-of-the-month-august-2026/',
        'https://flif.org/2026/10/01/tree-of-the-month-september-2026/',
        'https://flif.org/2026/10/28/tree-of-the-month-october-2026/',
    ]
    limits = ('Trunk bases retain the accepted 50 positions. Scale, branching, summer leaf colour '
              'and canopy spread are estimates. Photos show individual examples, not a survey.')

    def __init__(self, edition):
        assert edition == 373
        self.collection = bpy.data.collections['03_PUBLIC_REALM']

    def build(self):
        rows, keep = registry()
        street = retain_streets(bpy.data.objects[TRUNKS], keep, self.collection)
        canopy, stems = Batch(), Batch()
        fence = surface(bpy.data.objects['PARK211_perimeter_rails'])
        for i, origin, size in rows:
            tree(i, origin, size, canopy, stems, fence)
        bark = bpy.data.materials.new('SITE373_Plane_bark_warm_grey')
        bark.use_nodes = True
        bark.diffuse_color = (.244, .201, .139, 1)
        inputs = bark.node_tree.nodes['Principled BSDF'].inputs
        inputs['Base Color'].default_value = bark.diffuse_color
        inputs['Roughness'].default_value = .93
        materials = [*bpy.data.objects[CROWNS].data.materials, bark]
        return [street, stems.link(STEMS, self.collection, materials),
                canopy.link(CANOPY, self.collection, materials)]

    def verify_fit(self):
        rows, keep = registry()
        stems, canopy, street = [bpy.data.objects[k] for k in (STEMS, CANOPY, RETAINED)]
        assert triangle_signatures(street) == triangle_signatures(bpy.data.objects[TRUNKS], keep)
        count = len(components(street))
        assert count == 116 and len(stems.data.vertices) == len(rows) * 18
        for j, (_, start, _) in enumerate(rows):
            foot = sum((stems.data.vertices[j*18+i].co for i in range(6)), Vector())/6
            assert (foot - start).length < .0001
        leaves = {v for f in canopy.data.polygons if f.material_index < BARK for v in f.vertices}
        low = min(canopy.data.vertices[i].co.z for i in leaves)
        assert low > 3.55
        for obj in (canopy, stems):
            check = bmesh.new()
            check.from_mesh(obj.data)
            assert all(e.is_manifold and e.is_contiguous for e in check.edges)
            assert all(t.area > 1e-8 for t in obj.data.loop_triangles)
            check.free()
        # Keep the flight over the courts, occupied roofs, park gates and
        # adjoining buildings free of intrusions. Only crowns may intergrow.
        crown_surface, stem_surface = surface(canopy), surface(stems)
        checked = []
        for obj in bpy.data.objects:
            if obj.type != 'MESH' or obj.hide_render:
                continue
            exterior = any(c.name.endswith('_EXTERIOR') for c in obj.users_collection)
            if not exterior and not obj.name.startswith(('PARK', 'COURT', 'LINCOLN293', 'Context_way/')):
                continue
            corners = [obj.matrix_world @ Vector(v) for v in obj.bound_box]
            if any(max(c[i] for c in corners) < lo or min(c[i] for c in corners) > hi
                   for i, (lo, hi) in enumerate(((-111, 132), (80, 286), (.1, 25)))):
                continue
            other = surface(obj)
            assert not crown_surface.overlap(other) and not stem_surface.overlap(other), obj.name
            checked.append(obj.name)
        assert any(n.startswith('COURT248') for n in checked)
        assert any(n.startswith('PARK233_cafe') for n in checked)
        return dict(registeredStems=len(rows), unchangedStreetTrees=count, clearance=round(low, 3),
                    testedSurfaces=len(checked), leafMasses=sum(1 for f in canopy.data.polygons
                    if len(f.vertices) == 11) // 2, retainedTriangles=len(street.data.loop_triangles),
                    lighterReplacements={CANOPY: CROWNS})


EDITION = EntranceEdition(
    373, PRIOR / 'LSE_campus_detailed_v372.blend',
    '7da379c57b303e20fcb5accff843fe835fbd098c30db6309a0d7621d253335bd',
    PRIOR / 'stage372', OUTPUT / 'LSE_campus_detailed_v373.blend', OUTPUT / 'stage373',
    'Lincoln’s Inn Fields, branching trunks and layered crowns at fifty registered positions',
    (Park,),
)


def verify():
    verify_edition(EDITION)


if __name__ == '__main__':
    build(EDITION)

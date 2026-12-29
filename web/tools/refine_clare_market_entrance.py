"""Clare Market entrance to the Old Building Student Services Centre.

The AccessAble entrance survey establishes the step count and rail layout.
The two LSE images, the user's photographs and the landing survey establish
the planting, red sign profile and stone joints. Heights use the existing
door sill and paving. The reconstruction is not a measured access survey.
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
PRIOR = BASE / 'v373-verified'
OUTPUT = BASE / 'v374-verified'
SOURCE = 'OLD313_finish_OLD236_CLARE_continuous_entry_landing_edge_stone'
BED = 'OLD_CLARE165_jointed_planter_stone'
LEAVES = 'OLD_NEXT_STUDENT_dense_planter_leaves'
RED, WHITE = 'OLD_V53_Clare_red', 'OLD_V53_Clare_white'
PREFIX = 'OLD374_Clare_'
ORIGIN = Vector((-6.698912620544434, -37.83887481689453, 0))
RIGHT = Vector((-.8917353749275208, .45255717635154724, 0))
OUT = Vector((.45255717635154724, .8917353749275208, 0))
UP = Vector((0, 0, 1))
# Local x follows the facade to the right, d runs out onto Clare Market.
LEFT, CORNER, END = -8.39537, -4.67322, 8.09537
PAVEMENT, LANDING = .05, .805
TOP, RUN = 1.92, .28
FOOT = TOP + 4 * RUN
RISE = (LANDING - PAVEMENT) / 5
RAMP_END = 8.56
SOIL = .932
SIGN_START, SIGN_BASE, SIGN_HEIGHT = -5.17, .049, 2.45
SURVEY = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/student-services-centre-london'


def world(point):
    x, d, z = point
    return ORIGIN + x * RIGHT + d * OUT + z * UP


def local(point):
    delta = point - ORIGIN
    return Vector((delta.dot(RIGHT), delta.dot(OUT), point.z))


def ramp(x):
    u = max(0, min(1, (x - CORNER) / (RAMP_END - CORNER)))
    return LANDING - (LANDING - PAVEMENT) * u


def finish(role, linear, roughness, metallic=0):
    mat = bpy.data.materials.new(PREFIX + role)
    mat.use_nodes = True
    mat.diffuse_color = (*linear, 1)
    inputs = mat.node_tree.nodes['Principled BSDF'].inputs
    inputs['Base Color'].default_value = mat.diffuse_color
    inputs['Roughness'].default_value = roughness
    inputs['Metallic'].default_value = metallic
    return mat


class Mesh:
    """Each feature has one indexed mesh with closed solids and named finishes."""
    def __init__(self):
        self.vertices, self.faces, self.roles, self.smooth = [], [], [], []

    def solid(self, material, verts, faces, rounded=False):
        offset = len(self.vertices)
        self.vertices.extend(world(point) for point in verts)
        for face in faces:
            self.faces.append(tuple(offset + i for i in face))
            self.roles.append(material)
            self.smooth.append(rounded and len(face) <= 4)

    def loft(self, role, rings, rounded=False):
        size = len(rings[0])
        count = size * (len(rings) - 1)
        faces = [tuple(reversed(range(size))), tuple(range(count, count + size))]
        for start in range(0, count, size):
            for i in range(size):
                a, b = start + i, start + (i + 1) % size
                faces.append((a, b, b + size, a + size))
        self.solid(role, [v for row in rings for v in row], faces, rounded)

    def block(self, role, x0, x1, d0, d1, z0, z1, high_end=None):
        self.loft(role, [[(x, d0, z0), (x, d1, z0), (x, d1, z), (x, d0, z)]
                         for x, z in [(x0, z1), (x1, z1 if high_end is None else high_end)]])

    def pipe(self, role, path, radius, sides=6):
        points = list(map(Vector, path))
        rings = []
        for i, point in enumerate(points):
            axis = (points[min(len(points) - 1, i + 1)] - points[max(i - 1, 0)]).normalized()
            if i == 0:
                u = axis.cross(UP if abs(axis.z) < .96 else Vector((1, 0, 0))).normalized()
            else:
                u = (u - axis * u.dot(axis)).normalized()
            v = axis.cross(u)
            rings.append([point + radius * (u * cos(tau * j / sides) + v * sin(tau * j / sides))
                          for j in range(sides)])
        self.loft(role, rings, rounded=True)

    def link(self, name, collection):
        mesh = bpy.data.meshes.new(PREFIX + name)
        mesh.from_pydata(self.vertices, [], self.faces)
        slots = list(dict.fromkeys(self.roles))
        for mat in slots:
            mesh.materials.append(mat)
        for f, material, rounded in zip(mesh.polygons, self.roles, self.smooth, strict=True):
            f.material_index = slots.index(material)
            f.use_smooth = rounded
        normals = bmesh.new()
        normals.from_mesh(mesh)
        assert all(edge.is_manifold for edge in normals.edges)
        bmesh.ops.recalc_face_normals(normals, faces=list(normals.faces))
        normals.to_mesh(mesh)
        normals.free()
        assert not mesh.validate()
        obj = bpy.data.objects.new(PREFIX + name, mesh)
        collection.objects.link(obj)
        return obj


def retained_indices(source):
    keep = set(range(len(source.data.vertices)))
    removed = []
    for region in components(source):
        if len(region) != 8:
            continue
        points = [local(source.matrix_world @ source.data.vertices[i].co) for i in region]
        if min(v.y for v in points) > .12 and max(v.z for v in points) <= .731:
            removed.append(round(max(v.z for v in points), 3))
            keep.difference_update(region)
    assert sorted(removed) == [.22, .39, .56, .73]
    return keep


def retain_stone(collection):
    source = bpy.data.objects[SOURCE]
    keep = retained_indices(source)
    obj = source.copy()
    obj.data = source.data.copy()
    obj.name = obj.data.name = PREFIX + 'retained_stone'
    mesh = bmesh.new()
    mesh.from_mesh(obj.data)
    bmesh.ops.delete(mesh, geom=[v for v in mesh.verts if v.index not in keep], context='VERTS')
    mesh.to_mesh(obj.data)
    mesh.free()
    collection.objects.link(obj)
    return obj


def steps_and_ramp():
    g = Mesh()
    grey = finish('flamed_granite', (.245, .271, .293), .8)
    light = finish('granite_lighter', (.27, .299, .321), .79)
    joint = finish('stone_joint', (.11, .128, .136), .92)
    landing = finish('pale_paving', (.365, .382, .39), .83)
    # The original stone sill ends at d=.22. Bridge the recessed door line
    # and keep the upper paving level with the sill, clear of the door leaf.
    g.block(grey, -7.61, -6.075, -.533, -.13, .698, .7975)
    g.block(landing, LEFT, CORNER, .22, TOP, .02, LANDING)
    g.block(grey, LEFT, CORNER, .04, .22, .02, .65)
    for i in range(1, 5):
        front = FOOT - (i - 1) * RUN
        back = front - RUN
        z = PAVEMENT + i * RISE
        g.block(joint, LEFT, CORNER, back + .002, front - .01, .028, z - .018)
        edges = [LEFT, LEFT + .84, LEFT + 1.82, LEFT + 2.8, CORNER]
        for col, (x0, x1) in enumerate(zip(edges, edges[1:])):
            g.block(light if (i + col) % 4 == 0 else grey,
                    x0 + .002, x1 - .002, back, front, z - RISE - .006, z)
    # One continuous sloping strip follows the window line behind the bed.
    g.block(landing, CORNER, RAMP_END, .225, TOP, .014, LANDING, PAVEMENT)
    g.block(grey, CORNER, RAMP_END, .045, .225, .008, LANDING - .012, PAVEMENT)
    g.block(landing, RAMP_END, 9.12, .025, 1.02, -.04, .048)
    # Straight inlaid joints on the landing and transverse courses on the ramp.
    for i in range(1, 6):
        d = .22 + i * (TOP - .22) / 6
        g.block(grey, LEFT + .06, CORNER - .012, d, d + .008, LANDING - .004, LANDING + .001)
    for i in range(1, 10):
        x = CORNER + (RAMP_END - CORNER) * i / 10
        g.block(grey, x, x + .012, .225, TOP, ramp(x) - .004, ramp(x) + .001)
    return g


def planter():
    g = Mesh()
    stone = finish('honed_granite', (.35, .368, .384), .79)
    edge = finish('granite_coping', (.435, .447, .457), .78)
    soil = finish('garden_soil', (.048, .033, .016), .96)
    g.block(stone, CORNER, END, TOP, FOOT - .014, .018, .826)
    g.block(soil, CORNER + .105, END - .105, TOP + .10, FOOT - .15, .822, SOIL)
    # The vertical joints repeat more closely than the five window bays.
    span = (END - CORNER) / 22
    for i in range(22):
        a = CORNER + span * i
        g.block(stone, a + .0035, a + span - .0035, FOOT - .018, FOOT, .022, .82)
        g.block(edge, a + .0035, a + span - .0035, FOOT - .155, FOOT + .012, .826, .951)
    for x in (CORNER, END - .11):
        g.block(edge, x, x + .11, TOP, FOOT - .155, .826, .951)
    g.block(edge, CORNER + .11, END - .11, TOP, TOP + .103, .826, .951)
    return g


WALL_RAIL = -7.826
RETURN_RAIL = CORNER + .052
BRACKETS = (.087, .877)


def wall_face(d):
    # The return is skew to the entrance. Both plates sit below its projecting sill.
    return -8.035 + .0348 * (d - 2.02)


def rails():
    g = Mesh()
    steel = finish('brushed_stainless_steel', (.55, .575, .598), .31, .58)
    def ramp_arm(d):
        return [(RAMP_END, d, .955), (RAMP_END + .201, d, .955),
                (RAMP_END + .239, d, .935), (RAMP_END + .252, d, .899),
                (RAMP_END + .252, d, .778)]

    def stair_arm(x):
        return [(x, TOP + .032, 1.697), (x, FOOT - .027, 1.125),
                (x, FOOT + .015, 1.105), (x, FOOT + .108, 1.105),
                (x, FOOT + .151, 1.09), (x, FOOT + .167, 1.05), (x, FOOT + .167, .95)]

    d = TOP - .067
    g.pipe(steel, [(CORNER - .14, .30, 1.55), (CORNER - .14, .30, 1.657),
                   (CORNER - .119, .30, 1.697), (CORNER - .076, .30, 1.71),
                   (CORNER, .30, 1.71), *ramp_arm(.30)], .023)
    # The inner rail is a continuous bent tube around the corner of the bed.
    x = RETURN_RAIL
    g.pipe(steel, [*reversed(ramp_arm(d)), (x + .128, d, ramp(x + .128) + .905),
                   (x + .054, d, 1.705), (x + .016, d + .016, 1.706),
                   (x, d + .054, 1.705), *stair_arm(x)], .023)
    x = WALL_RAIL
    g.pipe(steel, [(x, TOP - .204, 1.56), (x, TOP - .204, 1.658),
                   (x, TOP - .19, 1.693), (x, TOP - .154, 1.71),
                   (x, TOP - .015, 1.71), *stair_arm(x)], .024)

    for d in (.30, TOP - .067):
        for i in range(10):
            x = CORNER + (RAMP_END - CORNER) * i / 9
            if i == 0:
                x += .23 if d > 1 else .022
            g.pipe(steel, [(x, d, ramp(x) - .012), (x, d, ramp(x) + .896)], .019)
    for u in BRACKETS:
        d = TOP + (FOOT - TOP) * u
        z = 1.71 - RISE * 4 * u
        g.pipe(steel, [(RETURN_RAIL, d, .931), (RETURN_RAIL, d, z - .009)], .019)
        wall = wall_face(d)
        seat = min(1.276, z - .096)
        g.pipe(steel, [(wall - .006, d, seat), (wall + .015, d, seat)], .047, 8)
        g.pipe(steel, [(wall + .009, d, seat), (WALL_RAIL - .031, d, seat),
                       (WALL_RAIL, d, seat + .025), (WALL_RAIL, d, z - .012)], .018)
    return g


def spindle(g, material, start, rings, end, *, rounded=False):
    """Join a set of cross-sections to two points without zero-area caps."""
    size = len(rings[0])
    vertices = [start, *(v for row in rings for v in row), end]
    last = len(vertices) - 1
    faces = []
    for i in range(size):
        a, b = i + 1, 1 + (i + 1) % size
        faces.extend([(0, b, a), (last, last - size + i, last - size + b - 1)])
        for j in range(len(rings) - 1):
            u, v = a + j * size, b + j * size
            faces.append((u, v, v + size, u + size))
    g.solid(material, vertices, faces, rounded)


def blade(g, material, root, angle, spread, rise, arch, width, sections=2):
    # A folded midrib catches light even when viewed along the bed.
    along = Vector((cos(angle), sin(angle), 0))
    side = Vector((-sin(angle), cos(angle), 0))
    rings = []
    for i in range(sections):
        t = (i + 1) / (sections + 1)
        lift = rise * t + 4 * arch * t * (1 - t)
        center = root + spread * t * along + UP * lift
        normal = (UP * spread - along * (rise + 4 * arch * (1 - 2 * t))).normalized()
        edge = width * sin(pi * t) * side
        fold = width * .24 * normal
        rings.append([center - edge, center + fold, center + edge, center - fold * .35])
    spindle(g, material, root, rings, root + along * spread + UP * rise)


def planted_bed():
    g = planter()
    rng = Random(374)
    foliage = Random(22)
    pick = rng.uniform
    shade = finish('evergreen', (.018, .051, .014), .84)
    laurel = finish('laurel', (.041, .105, .023), .73)
    tips = finish('new_growth', (.092, .169, .037), .66)
    olive = finish('sedge', (.151, .196, .054), .78)
    cane = finish('canna', (.045, .129, .041), .68)
    wine = finish('cordyline', (.071, .014, .021), .69)
    plum = finish('cordyline_shade', (.034, .011, .018), .78)
    gold = finish('canna_gold', (.96, .521, .015), .54)
    scarlet = finish('canna_scarlet', (.6, .04, .009), .62)
    # Interlocking evergreen cushions, with irregular young leaves on each crown.
    for i in range(15):
        x = CORNER + .495 + i * (END - CORNER - .99) / 14
        height = pick(.13, .28)
        for j in range(5):
            offset = Vector((pick(-.24, .24), pick(-.19, .19), pick(-.06, .054)))
            center = Vector((x, 2.48, SOIL + height * .53)) + offset
            rx, ry, rz = pick(.26, .411), pick(.17, .29), height + pick(.028, .087)
            rings = []
            for level, radius in [(-.31, 1), (.49, .83)]:
                points = []
                for k in range(8):
                    theta = tau * k / 8 + pick(-.128, .128)
                    r = radius * pick(.83, 1.15)
                    points.append(center + Vector((rx * r * cos(theta), ry * r * sin(theta),
                                                   rz * (level + pick(-.17, .17)))))
                rings.append(points)
            spindle(g, rng.choice([shade, shade, laurel]), center - UP * rz, rings, center + UP * rz, rounded=True)
            # Let small shoots break the lower outline facing the pavement.
            for k in range(4):
                angle = pi * (k + foliage.uniform(.12, .88)) / 4
                root = center + Vector((rx * .68 * cos(angle), ry * .68 * sin(angle), .047))
                blade(g, foliage.choice([shade, laurel, laurel, tips]), root, angle,
                      foliage.uniform(.122, .238), foliage.uniform(.051, .17), .056, .044, 1)
            for k in range(8):
                angle = tau * k / 8 + pick(-.25, .25)
                root = center + Vector((rx * .42 * cos(angle), ry * .42 * sin(angle), .48 * rz))
                blade(g, rng.choice([laurel, shade, tips]), root, angle,
                      pick(.075, .199), pick(.09, .239), .042, .038, 1)

    for x, d in [(-4.29, 2.39), (-3.17, 2.6), (-1.5, 2.49), (.69, 2.37), (1.78, 2.52),
                 (3.18, 2.47), (5.07, 2.57), (6.74, 2.38), (7.6, 2.53)]:
        root = Vector((x, d, SOIL - .028))
        for i in range(26):
            angle = i * 2.4
            blade(g, rng.choice([tips, olive]), root, angle, pick(.22, .478), pick(.21, .45),
                  pick(.105, .266), pick(.01, .026))
    for x in (-3.82, -1.035, 1.245, 4.17, 6.25):
        root = Vector((x, pick(2.394, 2.554), SOIL - .023))
        height = pick(.72, 1.02)
        for i in range(22):
            u = i / 22
            blade(g, rng.choice([plum, wine]), root, i * 2.4, .092 + .366 * u,
                  height * (1 - .53 * u), .124 * u, pick(.019, .044))

    for x, height, bloom in [(-2.68, 1.235, gold), (-2.394, .961, scarlet),
                             (2.56, 1.06, gold), (5.61, .92, scarlet)]:
        root = Vector((x, 2.53, SOIL - .028))
        tip = root + Vector((.095, -.018, height))
        g.pipe(cane, [root, tip], .014, 5)
        for i in range(11):
            u = i * .056
            blade(g, rng.choice([cane, laurel]), root.lerp(tip, u), i * 2.4,
                  pick(.174, .418), pick(.231, .413), .098, pick(.048, .113), 3)
        for i in range(13):
            blade(g, bloom, tip - UP * (.093 * i / 13), i * 2.4,
                  pick(.04, .114), pick(.058, .138), .038, .042)
    return g


def letter_profiles():
    """Profiles in units of letter height. The lower L and upper E meet the S."""
    left = [(0, 0), (.26, 0), (.26, .108), (.107, .108), (.107, 1), (0, 1)]
    middle = [(.264, 0)]

    def curve(a, b, c):
        start = middle[-1]
        for i in range(1, 17):
            t = i / 16
            u = 1 - t
            middle.append(tuple(u**3 * p + 3*u*u*t * q + 3*u*t*t * r + t**3 * s
                                for p, q, r, s in zip(start, a, b, c, strict=True)))

    curve((.446, 0), (.526, .099), (.526, .277))
    curve((.526, .451), (.36, .656), (.36, .767))
    curve((.36, .854), (.42, .892), (.526, .892))
    middle.append((.526, 1))
    curve((.358, 1), (.25, .91), (.25, .76))
    curve((.25, .603), (.42, .414), (.42, .27))
    curve((.42, .164), (.366, .108), (.264, .108))
    right = [(.53, 0), (.8, 0), (.8, .108), (.634, .108), (.634, .444), (.786, .444),
             (.786, .552), (.634, .552), (.634, .892), (.8, .892), (.8, 1), (.53, 1)]
    return [left, middle, right]


def letters(collection):
    base = finish('white_enamel', (.855, .875, .888), .36)
    face = finish('red_enamel', (.61, .002, .011), .305)
    objects = []
    for role, mat, back, front in [('letter_cores', base, 3.47, 4.02),
                                   ('letter_faces', face, 4.02, 4.034)]:
        g = Mesh()
        for profile in letter_profiles():
            g.loft(mat, [[(SIGN_START + x * SIGN_HEIGHT, d, SIGN_BASE + z * SIGN_HEIGHT)
                          for x, z in profile] for d in (back, front)])
        objects.append(g.link(role, collection))
    return objects


def surface_lookup(obj):
    mesh = obj.data
    return BVHTree.FromPolygons([obj.matrix_world @ v.co for v in mesh.vertices],
                                [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True)


def check_height(tree, x, d, expected, tolerance=.002):
    hit, _, _, _ = tree.ray_cast(world((x, d, 3)), -UP, 3.4)
    assert hit and abs(hit.z - expected) < tolerance, (x, d, expected, hit)
    return hit.z


class Clare:
    code = 'OLD'
    public_study = None
    archive = (SOURCE, BED, LEAVES, WHITE, RED, 'OLD_V53_Clare_soil',
               'OLD292_CLARE_retained_landing_handrails', 'OLD_NEXT_STUDENT_upright_broad_leaves',
               'OLD_NEXT_STUDENT_yellow_flower_heads')
    evidence = {
        'data/collections/old-ssc-2026/clare-market-entrance-survey.jpg': SURVEY,
        'data/collections/old-ssc-2026/clare-market-threshold-survey.jpg': SURVEY,
        'data/collections/old-clare-reference/front.png': 'Private front view supplied by the user',
    }
    references = (
        'https://www.lse.ac.uk/international-relations/news/2026/lse-politics-and-international-relations-ranked-fifth-in-2026-world-university-rankings-by-subject',
        'https://www.lse.ac.uk/all-images/lse-logo-on-campus.x349a9977.JPEG',
        'https://www.lse.ac.uk/all-images/lse-logo.xe14ef098.jpg',
    )
    limits = ('Step count and handrail arrangement follow AccessAble. Dimensions, sign depth, '
              'slope and seasonal planting are estimates from the photographs and the model sill. '
              'Photo publication does not establish capture date. No navigation or access guarantee.')

    def __init__(self, version):
        assert version == 374
        self.collection = bpy.data.collections['OLD_EXTERIOR']

    def build(self):
        return [retain_stone(self.collection), steps_and_ramp().link('entry', self.collection),
                rails().link('rails', self.collection), planted_bed().link('planted_granite_bed', self.collection),
                *letters(self.collection)]

    def verify_fit(self):
        def part(name):
            obj = self.collection.objects[PREFIX + name]
            assert not obj.hide_render
            assert all(tri.area > 1e-9 for tri in obj.data.loop_triangles)
            return obj

        original = bpy.data.objects[SOURCE]
        retained = part('retained_stone')
        assert len(retained.data.loop_triangles) == 360
        assert triangle_signatures(retained) == triangle_signatures(original, retained_indices(original))
        entry = surface_lookup(part('entry'))
        for x in (-7.7, -6.85, -5.61):
            for i in range(4):
                check_height(entry, x, FOOT - (i + .5) * RUN, PAVEMENT + (i + 1) * RISE)
            check_height(entry, x, TOP - .16, LANDING)
        check_height(entry, -6.84, -.315, .7975)
        check_height(surface_lookup(retained), -6.84, .09, LANDING)
        for d in (.398, 1.08, 1.746):
            for i in range(25):
                x = CORNER + (RAMP_END - CORNER) * (i + .5) / 25
                check_height(entry, x, d, ramp(x))
        rail = surface_lookup(part('rails'))
        for d in (.30, TOP - .067):
            for x in (-3.04, -.44, .5, 4.01, 7.52):
                check_height(rail, x, d, ramp(x) + .928, .004)
        side = surface_lookup(bpy.data.objects['OLD_V112_retained_Secondary_stone_facades'])
        for u in BRACKETS:
            d = TOP + (FOOT - TOP) * u
            z = 1.71 - RISE * 4 * u
            hit, _, _, _ = side.ray_cast(world((WALL_RAIL, d, min(1.276, z - .096))), -RIGHT, .5)
            assert hit and abs(local(hit).x - wall_face(d)) < .003
            assert WALL_RAIL - local(hit).x > .16
            for x in (WALL_RAIL, RETURN_RAIL):
                check_height(rail, x, d, z + .026, .013)
        gap = TOP - .067 - .30 - 2 * .023
        assert gap > 1.5
        bed = part('planted_granite_bed')
        shell, front = part('letter_cores'), part('letter_faces')
        structure = [local(o.matrix_world @ v.co) for o in (shell, front) for v in o.data.vertices]
        assert min(v.y for v in structure) > FOOT + .4
        assert min(v.x for v in structure) > -5.18 and max(v.x for v in structure) < -3.2
        assert abs(max(v.z for v in structure) - SIGN_BASE - SIGN_HEIGHT) < .001
        assert all(.01 < v.co.z < 2.4 for v in bed.data.vertices)
        return dict(retainedTriangles=360, lighterReplacements={bed.name: LEAVES, front.name: RED, shell.name: WHITE},
                    stepCount=5, riseM=round(RISE, 3), sillM=LANDING, rampClearM=round(gap, 3),
                    rampHeightChecks=75, railHeightChecks=14, bracketSeats=2, signWidthM=round(.8 * SIGN_HEIGHT, 3),
                    signHeightM=SIGN_HEIGHT, granitePanels=22)


EDITION = EntranceEdition(
    374, PRIOR / 'LSE_campus_detailed_v373.blend', '7acf3a8921d6221a4d7e9b755c90bcae8b15687ec6636e61941aa93e911e61d2',
    PRIOR / 'stage373', OUTPUT / 'LSE_campus_detailed_v374.blend', OUTPUT / 'stage374',
    'Old Building, Clare Market Student Services Centre steps, slope, planter and letters', (Clare,),
)


def verify():
    verify_edition(EDITION)


if __name__ == '__main__':
    build(EDITION)

"""Lincoln's Inn Fields forecourt, from the CKK stone sill to the street.

Local metres follow the frontage to the right, then out towards the park.
The photographs establish the materials, seating and street edge. The route
guide documents an uninterrupted approach, bollard spacing and three steps
by the seating. The grading and furniture dimensions are visual estimates.
"""
from functools import partial
from math import cos, pi, sin, tau
from random import Random
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import ExteriorMesh, exterior_finish
from refine_campus_entrances363 import LincolnFields, EntranceEdition, build, verify as verify_edition

BASE = ROOT / 'result/blender'
PRIOR, RESULT = BASE / 'v375-verified', BASE / 'v376-verified'
PREFIX = 'CKK376_Fields_'
ROUTE = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/route-plan-9-the-cheng-kin-ku-building-to-holborn-station'
SILL, STREET = .572, .032
CLEAR, SIDE = 3.94, 16.36
LANDING, EDGE = 1.38, 12.00
STEP, RUN = 8.78, .355
RISE = (SILL - STREET) / 3
finish = partial(exterior_finish, prefix=PREFIX)


def grade(d):
    t = max(0., min(1., (d - LANDING) / (EDGE - LANDING)))
    return SILL + t * (STREET - SILL)


def pavement(g, stone, band, riser):
    # Keep the existing projecting sills at .575 and the glass doors
    # clear of the new stone. A shallow run meets the mapped public footway.
    g.block(band, -SIDE, SIDE, .105, LANDING, -.08, SILL)
    g.loft(stone, [[(x, LANDING, -.08), (x, EDGE, -.08), (x, EDGE, STREET),
                    (x, LANDING, SILL)] for x in (-CLEAR, CLEAR)])
    # The existing footway turns near the crossing. Match its inner edge
    # and finish 8 mm above the .024 m pavement to prevent depth shimmer.
    street_edge = [(-SIDE, 12.11), (-16.005, 13.63), (-14.58, 14.48),
                   (-12.91, 14.88), (-11.05, 15.35), (SIDE, 13.69)]
    g.loft(band, [[(x, EDGE, -.08), (x, d, -.08), (x, d, STREET),
                   (x, EDGE, STREET)] for x, d in street_edge])
    for direction in (-1, 1):
        a, b = sorted((CLEAR * direction, SIDE * direction))
        g.block(stone, a, b, LANDING, STEP, -.08, SILL)
        for i in range(1, 3):
            front = STEP + RUN * i
            g.block(riser, a, b, front - RUN, front, -.08, SILL - i * RISE)
        g.block(band, a, b, STEP + 2*RUN, EDGE, -.08, STREET)
        # The nosings sit slightly proud of the face, with a dark end return.
        for i in range(3):
            d = STEP + RUN * i
            z = SILL - RISE * i
            g.block(band, a, b, d - .045, d + .018, z - .034, z + .002)


def kerb_and_rail(g, kerb, steel, glass):
    for side in (-1, 1):
        x = side * (CLEAR + .068)
        # A clear glass edge separates the bench platform from the central grade.
        g.block(kerb, x - .069, x + .069, 2.96, STEP - .04, .146, SILL + .058)
        g.block(glass, x - .01, x + .01, 2.99, STEP - .11, SILL + .055, SILL + .894)
        g.block(steel, x - .022, x + .022, 2.971, STEP - .095, SILL + .889, SILL + .923)
        for d in (2.99, 5.88, STEP - .116):
            g.block(steel, x - .023, x + .023, d - .021, d + .021, SILL, SILL + .89)
        # Stairs flank the central approach. Keep both handrail ends level.
        for offset in (4.21, 15.94):
            x = side * offset
            for d, z in ((STEP - .3, SILL), (STEP + RUN*2 + .28, STREET)):
                g.pipe(steel, [(x, d, z - .02), (x, d, z + .93)], .029, 6)
            g.pipe(steel, [(x, STEP - .48, SILL + .93), (x, STEP - .045, SILL + .93),
                           (x, STEP + 2*RUN + .05, STREET + .93),
                           (x, STEP + 2*RUN + .46, STREET + .93)], .026, 6)


def bollards(g, steel, amber, graphite):
    # Clear width 1.70 m between adjacent 110 mm posts.
    d = 11.79
    for i in (-1.5, -.5, .5, 1.5):
        x = i * 1.81
        base = grade(d)
        # Reuse circle vertices at the two amber bands and the metal cap.
        levels = [(-.01, .055), (.721, .055), (.758, .055), (.796, .055),
                  (.828, .055), (.875, .055), (.886, .046)]
        count = 8
        g.loft(steel, [[(x + r*cos(tau*k/count), d + r*sin(tau*k/count), base + h)
                        for k in range(count)] for h, r in levels], rounded=True)
        for layer in (1, 3, 5):
            start = len(g.roles) - (len(levels) - 1 - layer) * count
            g.roles[start:start+count] = [amber if layer < 5 else graphite] * count


def hedge(g, x, colours):
    # Two interlocking evergreen rows, irregular along the planter. Keep the
    # silhouette continuous even on the untextured first view of the campus.
    random = Random(83 if x < 0 else 73)
    for row in range(2):
        rings = []
        for i in range(9):
            d = 4.015 + .336 * i + row * .035
            apex = .3 if i in (0, 8) else random.uniform(.47, .74)
            centre = x + (-.151 if row == 0 else .151) + random.uniform(-.05, .05)
            contour = []
            for k in range(6):
                t = tau*k/6 + .265 + random.uniform(-.155, .155)
                radius = (.265 if i in (0, 8) else .347) * random.uniform(.84, 1.12)
                height = apex*(.435 + .585*sin(t))
                contour.append((centre + radius*cos(t), d + random.uniform(-.064, .064),
                                SILL + .78 + height))
            rings.append(contour)
        g.loft(colours[row], rings, rounded=True)


def seats(g, graphite, coping, wall, soil, leaves, tactile):
    # Low stone seat slabs span two recessed pedestals, beside dark raised beds.
    # Preserve a through-route behind them along the front windows.
    for side in (-1, 1):
        for centre in (6.18, 10.61):
            x = side * centre
            d = 5.23 if centre < 7 else 6.65
            g.block(coping, x - 1.58, x + 1.58, d - .39, d + .39, SILL + .31, SILL + .46)
            for leg in (-1.15, 1.15):
                g.block(graphite, x + leg - .172, x + leg + .172, d - .315, d + .315, SILL - .01, SILL + .313)
        x = side * 8.23
        g.block(wall, x - .44, x + .44, 3.85, 6.91, SILL - .01, SILL + .78)
        g.block(soil, x - .392, x + .392, 3.91, 6.85, SILL + .773, SILL + .788)
        hedge(g, x, leaves)
        a, b = sorted((side*4.49, side*15.69))
        g.block(tactile, a, b, STEP - .9, STEP - .165, SILL - .01, SILL + .003)


class Forecourt(LincolnFields):
    evidence = {
        **LincolnFields.evidence,
        'data/collections/campus-photo-evidence-2026/ckk-lincolns-inn-fields-2026-09-18-2846553105-preview.jpg':
            'https://www.shutterstock.com/image-photo/london-uk-sep-18-2026-260nw-2846553105.jpg',
    }
    references = [ROUTE]
    limits = ('The LSE property handbook, two September street views and the AccessAble route guide '
              'inform the arrangement of the bollards, seating and three risers. The grade, paving, '
              'side returns and dimensions are estimates. This is not an accessibility survey.')

    def surface(self, p):
        x, d, z = p
        return self.point(x, -d, z)

    def build(self):
        stone = finish('granite', (.204, .194, .191), .83)
        riser = finish('granite_riser', (.142, .146, .159), .8)
        band = finish('kerb', (.329, .32, .295), .79)
        steel = finish('stainless_steel', (.472, .497, .518), .33, .66)
        charcoal = finish('graphite', (.056, .064, .069), .8)
        glass = finish('edge_glass', (.545, .695, .698), .15)
        glass.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value = .92
        glass['webOpacity'] = .148
        glass['webClosedGlazing'] = True
        court, fixtures = (ExteriorMesh(self.surface, PREFIX) for _ in range(2))
        pavement(court, stone, band, riser)
        kerb_and_rail(fixtures, riser, steel, glass)
        bollards(fixtures, steel, finish('amber', (.913, .363, .037), .36), charcoal)
        seats(fixtures, charcoal, finish('seat_granite', (.388, .404, .412), .74),
              finish('planter_enamel', (.091, .1, .101), .5, .165),
              finish('soil', (.059, .044, .031), .95),
              [finish('laurel_foliage', (.041, .097, .037), .8),
               finish('leaf_foliage', (.098, .159, .063), .79)],
              finish('tactile_paving', (.274, .247, .196), .88))
        return [court.link('approach', self.collection), fixtures.link('street_furniture', self.collection)]

    def verify_fit(self):
        prior = LincolnFields(363).verify_fit()
        def tree(name):
            ob = bpy.data.objects[name]
            assert not ob.hide_render
            return BVHTree.FromPolygons([ob.matrix_world @ v.co for v in ob.data.vertices],
                                        [tuple(p.vertices) for p in ob.data.polygons])

        ground, street = (tree(PREFIX + name) for name in ('approach', 'street_furniture'))
        def height(mesh, x, d):
            hit = mesh.ray_cast(self.surface((x, d, 2.25)), Vector((0, 0, -1)))[0]
            assert hit is not None, (x, d)
            return hit.z

        sill = tree('CKK_NEXT_ENVELOPE_projecting_sills')
        assert abs(height(sill, 0, .44) - height(ground, 0, .47)) < .004
        for x in (-3.7, 0, 3.7):
            for i in range(23):
                d = .47 + i * .61
                assert abs(height(ground, x, d) - grade(d)) < .0002
        for side in (-1, 1):
            for i in range(4):
                assert abs(height(ground, side*6.25, STEP + (i-.5)*RUN) - (SILL-i*RISE)) < .0002
            for offset in (.905, 2.715):
                assert abs(height(street, side*offset, 11.79) - (grade(11.79)+.886)) < .001
            assert abs(height(street, side*6.18, 5.23) - (SILL+.46)) < .0002
        return dict(recess=prior, landing=SILL, pavement=STREET, steps=3, clearPostSpacing=1.70)


FORECOURT = EntranceEdition(
    376, PRIOR / 'LSE_campus_detailed_v375.blend', '4a24a6b9e66f2390647f3bedcd4a4ea145012cfdfbf8179e8c198e36bf9cbcdd',
    PRIOR / 'stage375', RESULT / 'LSE_campus_detailed_v376.blend', RESULT / 'stage376',
    "Cheng Kin Ku Building, Lincoln's Inn Fields forecourt, approach and seating", (Forecourt,),
)


PORTICO = 'CKK377_Portico_'
ARCH = 'CKK316_radiating_stone'
LETTERING = 'CKK291_building_name_on_entry_frieze'


def arch(g, palette):
    # The stone returns are radial at the fanlight, then stop against the
    # adjacent window jambs and the horizontal course over the upper windows.
    def ring(a, b, d):
        points = []
        for i in range(4):
            t = a + (b - a) * i/3
            points.append((1.378*cos(t), d, 5.3 + 1.378*sin(t)))
        for i in range(3, -1, -1):
            t = a + (b - a) * i/3
            r = min(2.521 / max(abs(cos(t)), .01), 2.791 / max(sin(t), .01))
            points.append((r*cos(t), d, 5.3 + r*sin(t)))
        return points

    for i in range(13):
        a, b = i*pi/13, (i+1)*pi/13
        # Vary the depth slightly, keeping the keystone proud of its neighbours.
        a += .004 if i else 0
        b -= .004 if i < 12 else 0
        d = .255 if i == 6 else .195 + (i % 3)*.005
        g.loft(palette[i % len(palette)], [ring(a, b, .098), ring(a, b, d)])


def window_heads(g, palette):
    # Photograph shows a flat arch with splayed ends above the ground glass.
    for centre in (-7., -3.5, 3.5, 7.):
        for i in range(5):
            a, b = i/5 - .5, (i+1)/5 - .5
            low0, low1 = centre + 1.91*a + .006, centre + 1.91*b - .006
            top0, top1 = centre + 2.595*a + .008, centre + 2.595*b - .008
            g.loft(palette[(i+1)%3], [[(low0, d, 4.265), (low1, d, 4.265),
                                        (top1, d, 5.116), (top0, d, 5.116)]
                                       for d in (.106, .196 if i == 2 else .176)])


def mouldings(g, warm, light, shadow):
    for x in (-1.6, 1.6):
        g.block(warm, x - .329, x + .329, .319, 1.082, .538, .849)
        g.block(light, x - .352, x + .352, .294, 1.111, .848, .924)
        for profile in (((.906, .297), (.957, .297), (1.03, .249), (1.046, .252)),
                        ((4.155, .249), (4.181, .254), (4.225, .303), (4.324, .307))):
            g.loft(warm, [[(x + r*cos(tau*i/14), .70 + r*sin(tau*i/14), z)
                           for i in range(14)] for z, r in profile], rounded=True)

    # Dentils rest on the reveal behind the projecting drip.
    for i in range(-9, 10):
        x = i * .216
        g.block(light, x - .067, x + .067, 1.016, 1.179, 4.949, 5.068)
    g.block(shadow, -2.052, 2.052, 1.017, 1.034, 4.942, 5.068)
    g.block(warm, -2.124, 2.124, .243, 1.212, 5.066, 5.126)
    g.block(light, -2.201, 2.201, .37, 1.237, 5.165, 5.224)
    g.block(shadow, -2.158, 2.158, .34, 1.148, 5.229, 5.261)
    g.block(warm, -2.22, 2.22, .195, 1.206, 5.255, 5.292)


class Portico(Forecourt):
    archive = (ARCH, LETTERING)
    limits = ('Name width, stone colours, joint depths and column profiles follow the front photograph '
              'and September views. The original fanlight, door glazing and columns remain in place.')

    def nameplate(self, ink):
        font = bpy.data.curves.new(PORTICO + 'outline', 'FONT')
        font.body = 'Cheng Kin Ku Building'
        font.align_x = 'CENTER'
        font.size = .28
        font.resolution_u = 3
        font.extrude = .008
        preview = bpy.data.objects.new(PORTICO + 'type', font)
        self.collection.objects.link(preview)
        bpy.context.view_layer.update()
        try:
            eval_obj = preview.evaluated_get(bpy.context.evaluated_depsgraph_get())
            data = bpy.data.meshes.new_from_object(eval_obj)
        finally:
            bpy.data.objects.remove(preview, do_unlink=True)
            bpy.data.curves.remove(font)
        coords = [v.co.copy() for v in data.vertices]
        left, right = min(p.x for p in coords), max(p.x for p in coords)
        foot, top = min(p.y for p in coords), max(p.y for p in coords)
        for v, p in zip(data.vertices, coords, strict=True):
            x = (p.x - left) * 2.67 / (right - left) - 1.335
            h = (p.y - foot) * .217 / (top - foot) + 4.591
            v.co = self.surface((x, 1.062 + p.z, h))
        data.name = PORTICO + 'building_name'
        assert not data.validate()
        data.update()
        data.materials.append(ink)
        obj = bpy.data.objects.new(data.name, data)
        self.collection.objects.link(obj)
        return obj

    def build(self):
        limestone = partial(exterior_finish, prefix=PORTICO)
        palette = [limestone('limestone', (.663,.647,.598), .79),
                   limestone('light_limestone', (.726,.708,.662), .78),
                   limestone('warm_limestone', (.621,.6,.548), .8)]
        frame = ExteriorMesh(self.surface, PORTICO)
        arch(frame, palette)
        window_heads(frame, palette)
        mouldings(frame, palette[0], palette[1], limestone('recess', (.236,.212,.194), .91))
        return [frame.link('stonework', self.collection),
                self.nameplate(bpy.data.materials['CKK291_name_dark_lettering'])]

    def verify_fit(self):
        approach = Forecourt(376).verify_fit()
        letters = bpy.data.objects[PORTICO + 'building_name']
        coords = [letters.matrix_world @ v.co - self.origin for v in letters.data.vertices]
        assert max(p.dot(self.u) for p in coords) < 1.336
        assert min(p.dot(self.u) for p in coords) < -1.334
        assert abs(min(-p.dot(self.v) for p in coords) - 1.054) < .0002
        assert all(4.59 < p.z < 4.809 for p in coords)
        stone = bpy.data.objects[PORTICO + 'stonework']
        tree = BVHTree.FromPolygons([stone.matrix_world @ v.co for v in stone.data.vertices],
                                    [tuple(f.vertices) for f in stone.data.polygons])
        for i in range(13):
            t = (i + .5)*pi/13
            for r in (1.39, 1.87, 2.45):
                p = self.surface((r*cos(t), 1., 5.3 + r*sin(t)))
                assert tree.ray_cast(p, self.v, 1.)[0] is not None
        for x in (-7., -3.5, 3.5, 7.):
            for i in range(-2,3):
                p = self.surface((x + i*.45, .6, 4.72))
                assert tree.ray_cast(p, self.v, .5)[0] is not None
        return dict(approach=approach, nameWidth=2.67, archStones=13, flatArchStones=20,
                    lighterReplacements={letters.name: LETTERING})


FINAL = BASE / 'v377-verified'
EDITION = EntranceEdition(
    377, FORECOURT.model, 'bce43075667f59e73feac2d62024b3603d375af1aef736184d4ca81a485ae169',
    FORECOURT.stage, FINAL / 'LSE_campus_detailed_v377.blend', FINAL / 'stage377',
    "Cheng Kin Ku Building entrance, ashlar, arch and name lettering", (Portico,),
)


def verify():
    verify_edition(EDITION)


if __name__ == '__main__':
    if not FORECOURT.model.exists():
        build(FORECOURT)
    build(EDITION)

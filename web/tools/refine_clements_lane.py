"""Register the White Horse and the return of St Clement's Lane on the Sheffield Street grid."""

from math import cos, sin, pi, tau
from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import ExteriorMesh, exterior_finish
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT/'result/blender/v377-verified/LSE_campus_detailed_v377.blend'
BASE_SHA = 'b18130a2bb2969d18a68c48f9c4720ae7e97acc411e1a11c74724a73a7f39073'
BASE_PROOF = BASE.parent/'stage377'
TARGET = BASE.parent.with_name('v378-verified')
DESTINATION = TARGET/'LSE_campus_detailed_v378.blend'
OUTPUT = TARGET/'stage378'
COLLECTIONS = {'CONTEXT': '01_CITY_CONTEXT_estimated_heights', 'SITE': '00_SITE'}
PARTS = {'CONTEXT': 'WhiteHorse_', 'SITE': 'ClementsLane_'}
SCOPE = '2 St Clement’s Lane shopfront and upper windows, Sheffield Street junction, inlaid street edges and outdoor tables.'
SOURCES = {
    'front': 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=59',
    'street': 'https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-new-2848813329',
    'junction': 'https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-aerial-2848876823',
    'parcel': '© OpenStreetMap contributors, way/309646651 (ODbL), checked 2026-03-05',
    'limits': ('Street and overhead views dated 2026-09-21. Shopfront photo in the 2026/27 LSE '
               'handbook is undated. Use its sign spelling. Storey divisions, coat of paint, relief, '
               'paving, joinery and movable furniture are visual estimates. No pub interior or photos embedded.'),
}
REFERENCES = {
    'streets/derived/buildings.geojson': 'cd3f2ccd221093ce3851ab47d9613cc971ed1856a8bf358d3ce708991669543e',
    'campus-photo-evidence-2026/sheffield-street-2026-09-21-2848876823-preview.jpg':
        '094b60c20b4b28637c96a3684e5ac6db498fb23efefc0dafd0adf80fd1367bad',
}
WALL = 'Context_way/309646651_wall_0_5'
LEFT = Vector((-37.55530166626, 1.84702348709, 0))
RIGHT = Vector((-33.23749160767, .27825400233, 0))
WIDTH = (RIGHT - LEFT).length
AXIS = (RIGHT - LEFT).normalized()
OUT = Vector((AXIS.y, -AXIS.x, 0))
UP = Vector((0, 0, 1))


def project(point):
    x, d, z = point
    return LEFT + AXIS*x + OUT*d + UP*z


def mesh(code):
    return ExteriorMesh(project, PARTS[code])


def finish(code, specs):
    return SimpleNamespace(**{
        name: exterior_finish(name, *values, prefix=PARTS[code]) for name, values in specs.items()
    })


def coats():
    m = finish('CONTEXT', {
        'enamel': ((.014, .019, .022), .32, .16),
        'blue': ((.014, .044, .114), .46, .22),
        'ochre': ((.825, .48, .112), .31, .48),
        'glass': ((.057, .097, .126), .17),
        'tavern_glass': ((.067, .062, .052), .154),
        'paint': ((.864, .824, .717), .45),
        'linen': ((.577, .421, .251), .77),
        'claret': ((.29, .014, .029), .35),
        'plaster': ((.74, .702, .627), .87),
        'reveal': ((.267, .242, .219), .74),
        'lamp': ((1, .522, .12), .36),
        'foliage': ((.062, .143, .023), .75),
        'violet': ((.246, .174, .59), .7),
    })
    inputs = m.lamp.node_tree.nodes['Principled BSDF'].inputs
    inputs['Emission Color'].default_value = (1., .54, .16, 1.)
    inputs['Emission Strength'].default_value = 1.45
    m.lamp['webEmission'] = True
    return m


def post(g, role, x, d, sections, sides=8):
    """A horizontal section is a pair of height and radius."""
    angles = [tau*(i+.5)/sides for i in range(sides)]
    g.loft(role, [[(x + r*cos(a), d + r*sin(a), z) for a in angles] for z, r in sections])


def letters(g, role, line, x, d, z, width, height):
    # Bake Blender's built-in outlines as small raised metal faces.
    curve = bpy.data.curves.new('Sign lettering', 'FONT')
    curve.body = line
    curve.space_character = 1.12
    curve.resolution_u = 3
    curve.extrude = .027
    obj = bpy.data.objects.new('Typesetting', curve)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    outlines = obj.to_mesh()
    try:
        # Join the cap and side rings before the solid is audited.
        joined = bmesh.new()
        joined.from_mesh(outlines)
        bmesh.ops.remove_doubles(joined, verts=list(joined.verts), dist=1e-5)
        joined.to_mesh(outlines)
        joined.free()
        pts = [v.co for v in outlines.vertices]
        a, b = [min(p[i] for p in pts) for i in (0, 1)]
        w, h = max(p.x for p in pts)-a, max(p.y for p in pts)-b
        g.solid(role, [(x+width*((p.x-a)/w-.5), d+p.z*height, z+height*((p.y-b)/h-.5)) for p in pts],
                [tuple(f.vertices) for f in outlines.polygons])
    finally:
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.curves.remove(curve)


def shopfront(m):
    g = mesh('CONTEXT')
    block = g.block
    block(m.enamel, .01, WIDTH-.01, .012, .112, .041, 4.23)
    # A glazed sash to the left of a recessed public entrance.
    for x0, x1 in [(.04, 1.03), (2.86, 3.09), (4.29, 4.56)]:
        block(m.enamel, x0, x1, .108, .321, .061, 3.51)
        for base, h, depth in [(.062, .245, .374), (.306, .039, .359), (3.34, .14, .39)]:
            block(m.enamel, x0-.022, x1+.02, .31, depth, base, base+h)
    block(m.claret, .145, .914, .318, .348, .416, 3.28)
    for x in (.216, .842):
        block(m.ochre, x-.008, x+.008, .347, .357, .554, 3.152)
    for z in (.55, 3.15):
        block(m.ochre, .21, .849, .347, .357, z, z+.012)
    # The small print is unreadable in the reference. Show the gold rules only.
    for z in (.822, 1.21, 2.383, 2.767):
        block(m.ochre, .323, .735, .347, .359, z, z+.012)
    block(m.enamel, 1.02, 2.865, .1, .263, .058, .662)
    block(m.paint, 1.048, 2.85, .118, .274, .663, 3.195)
    block(m.claret, 1.114, 2.784, .27, .303, .746, .969)
    block(m.tavern_glass, 1.114, 2.784, .267, .283, 1.023, 3.128)
    # Gathered cream curtains seen through the upper sash. The stripes
    # follow their folds instead of clipping through the white glazing bars.
    for mid, side in ((1.119,1), (2.778,-1)):
        for i in range(7):
            x = mid+side*i*.052
            g.loft(m.linen if i%2 == 0 else m.paint, [
                [(x+side*offset, d, 3.12) for offset, d in ((0,.281),(.052,.281),(.052,.291),(0,.291))],
                [(mid+(x-mid)*.41+side*offset, d, 2.351)
                 for offset, d in ((0,.281),(.022,.281),(.022,.292),(0,.292))],
                [(mid+(x-mid)*.63+side*offset, d, 1.924)
                 for offset, d in ((0,.281),(.033,.281),(.033,.291),(0,.291))],
            ])
    for x in (1.069, 2.827):
        block(m.paint, x-.055, x+.055, .234, .333, .651, 3.215)
    for z in (.663, .986, 1.908, 3.161):
        block(m.paint, 1.099, 2.799, .268, .316, z-.037, z+.037)
    for i in range(1, 5):
        x = 1.116 + i*.333
        block(m.paint, x-.015, x+.015, .291, .314, 1.933, 3.151)
    for z in (2.329, 2.735):
        block(m.paint, 1.118, 2.779, .286, .313, z-.013, z+.013)
    for z in (.554, .613):
        block(m.enamel, .976, 2.938, .214, .448, z, z+.052)
    block(m.enamel, 3.082, 4.321, .083, .164, .066, 3.445)
    block(m.tavern_glass, 3.188, 4.22, .158, .186, .807, 3.268)
    block(m.paint, 3.71, 3.933, .186, .195, 1.088, 1.39)
    for z in (1.294,1.248,1.211,1.177):
        block(m.enamel, 3.758, 3.89, .194, .198, z, z+.012)
    for z in (.83, 2.568, 3.264):
        block(m.enamel, 3.105, 4.249, .18, .243, z-.055, z+.056)
    for x in (3.395, 3.836):
        block(m.claret, x-.188, x+.188, .159, .19, .24, .671)
    block(m.ochre, 3.116, 4.292, .151, .398, .081, .11)
    g.pipe(m.ochre, [(3.262, .182, z) for z in (1.092, 1.524)], .022)
    block(m.enamel, 3.125, 4.20, .172, .467, .979, 1.037)
    block(m.claret, 3.125, 4.20, .172, .474, 1.036, 1.058)
    for x in (3.213, 4.129):
        block(m.enamel, x-.028, x+.029, .374, .444, .068, .991)
    block(m.enamel, .022, 4.568, .101, .449, 3.472, 4.169)
    block(m.enamel, .008, 4.58, .174, .543, 4.143, 4.252)
    for z in (3.538, 4.078):
        block(m.ochre, .102, 4.49, .448, .456, z, z+.015)
    letters(g, m.ochre, 'YE OLD WHITE HORSE', WIDTH/2, .454, 3.818, 3.73, .266)
    return g.link('joinery', bpy.data.collections[COLLECTIONS['CONTEXT']])


def upper_floors(m):
    g = mesh('CONTEXT')
    # Keep the party walls and roof of the georeferenced building intact.
    g.block(m.plaster, .007, WIDTH-.007, .004, .133, 4.096, 16.988)
    for base in (5.031, 8.26, 11.46, 14.532):
        h = 1.902 if base < 13 else 1.528
        for x in (1.206, 3.362):
            g.block(m.reveal, x-.644, x+.644, .124, .176, base, base+h)
            g.block(m.glass, x-.535, x+.535, .168, .187, base+.061, base+h-.058)
            for dx in (-.564, .564, -.18, .18):
                r = .012 if abs(dx)<.5 else .041
                g.block(m.paint, x+dx-r, x+dx+r, .179, .206, base+.036, base+h-.036)
            for i in range(5):
                r = .012 if i%2 else .032
                z = base+.045+(h-.09)*i/4
                g.block(m.paint, x-.584, x+.584, .184, .211, z-r, z+r)
            g.block(m.paint, x-.677, x+.677, .09, .34, base-.103, base+.003)
    for z, depth in ((4.326, .266), (16.731, .235), (16.838, .32)):
        g.block(m.paint, .006, WIDTH-.006, .134, depth, z, z+.108)
    return g.link('sashes', bpy.data.collections[COLLECTIONS['CONTEXT']])


def fittings(m):
    g = mesh('CONTEXT')
    # Projecting two-sided sign visible along the lane, hung clear of the sash.
    g.block(m.blue, .171, .339, .129, .546, 4.264, 5.08)
    g.block(m.blue, .209, .308, .44, 1.704, 4.824, 4.907)
    g.pipe(m.blue, [(.256, .49, 4.439), (.256, .981, 4.824)], .031)
    for y in (.821, 1.521):
        g.pipe(m.ochre, [(.256, y, 4.575), (.256, y, 4.824)], .014)
    g.block(m.enamel, .185, .327, .681, 1.647, 3.632, 4.582)
    g.block(m.enamel, .13, .38, .632, 1.696, 4.552, 4.617)
    for side in (-1, 1):
        x = .256 + side*.079
        g.block(m.claret, x-.012, x+.012, .737, 1.592, 3.697, 3.972)
        for z in (3.692, 4.519):
            g.block(m.ochre, x-.016, x+.016, .735, 1.592, z, z+.014)
        for y in (.732, 1.579):
            g.block(m.ochre, x-.016, x+.016, y, y+.017, 3.695, 4.529)
        # A pale horse silhouette above a burgundy ground.
        shape = [(.838,4.084), (.906,4.219), (1.203,4.227), (1.304,4.394), (1.313,4.454),
                 (1.354,4.399), (1.482,4.318), (1.457,4.253), (1.371,4.272), (1.296,4.06),
                 (1.398,4.098), (1.468,4.007), (1.392,4.037), (1.228,3.981), (1.199,4.044),
                 (1.032,4.039), (.934,3.927), (.981,3.841), (.895,3.886), (.936,4.117),
                 (.807,4.024)]
        g.loft(m.paint, [[(x+dx, d, z) for d, z in shape] for dx in (-.014,.014)])
    # Narrow outdoor ledge with paired cast feet, below the sign panel.
    g.block(m.enamel, .235, 1.647, .427, .832, .778, .816)
    g.block(m.claret, .232, 1.65, .425, .835, .816, .844)
    for x in (.509, 1.392):
        post(g, m.reveal, x, .656, [(.072,.034), (.784,.034)])
        for i in range(3):
            a = (i+.25)*tau/3
            g.pipe(m.enamel, [(x,.656,.199), (x+.214*cos(a),.656+.214*sin(a),.085)], .019)
    for x in (.542, 4.32):
        g.pipe(m.enamel, [(x, .304, 3.339), (x, .784, 3.339), (x, .784, 3.274)], .026)
        post(g, m.enamel, x, .784, [(3.145, .253), (3.181, .253), (3.302, .068)], 6)
        post(g, m.lamp, x, .784, [(2.835, .11), (3.144, .209)], 6)
        post(g, m.enamel, x, .784, [(2.748, .026), (2.798, .119), (2.836, .13)], 6)
        for i in range(6):
            a = tau*(i+.5)/6
            g.pipe(m.enamel, [(x+r*cos(a), .784+r*sin(a), z) for z,r in [(2.816,.11), (3.162,.214)]], .011, 4)
        # Bracket and chains terminate on the three basket ears.
        cx, d = (x+.061 if x<1 else x-.136), .69
        g.pipe(m.enamel, [(cx,.292,2.425), (cx,d,2.425)], .02)
        for i in range(3):
            a = i*tau/3
            g.pipe(m.enamel, [(cx,d,2.422), (cx+.20*cos(a),d+.20*sin(a),1.907)], .007, 4)
        post(g, m.enamel, cx, d, [(1.646,.109), (1.831,.222), (1.879,.244)])
        post(g, m.foliage, cx, d, [(1.771,.204), (1.915,.296), (2.053,.12)])
        for i in range(13):
            a = i*tau/13
            h = 1.902+.09*sin(2.2*i)
            xx, yy = cx+.237*cos(a), d+.237*sin(a)
            post(g, m.foliage, xx, yy, [(h-.235-.08*sin(i),.031), (h-.053,.108), (h+.042,.07)], 5)
            post(g, (m.violet,m.ochre,m.paint)[i%3], xx+.063*cos(a), yy+.067*sin(a),
                 [(h-.052,.014), (h+.014,.065), (h+.067,.018)], 5)
            if i%2:
                post(g, m.violet, xx+.063*cos(a+.47), yy+.063*sin(a+.47),
                     [(h-.116,.01), (h-.071,.047), (h-.03,.023)], 5)
    return g.link('lanterns_and_sign', bpy.data.collections[COLLECTIONS['CONTEXT']])


def surfaces():
    return finish('SITE', {
        'setts': ((.155, .162, .161), .87),
        'stone': ((.358, .369, .359), .8),
        'granite': ((.467, .475, .451), .83),
        'iron': ((.044, .045, .04), .57, .36),
        'paint': ((.805, .595, .084), .69),
        'ash': ((.257, .113, .049), .53),
        'stain': ((.082, .045, .029), .59),
    })


# The back of the granite channel turns with the Parish Hall basement rail.
MOUTH, END = -5.32, 14.6
INSIDE, OUTSIDE = 1.772, 5.018
LEVEL = .054


def far(x):
    return max(3.925, OUTSIDE - max(0, x+3.05)*.094)


def roadway(m):
    g = mesh('SITE')
    # Walking surfaces and gutter meet flush, with the yellow returns kept
    # just above the sett joint shader to avoid depth fighting.
    def strip(role, knots, bottom, top):
        g.loft(role, [[(x, d0, bottom), (x, d1, bottom), (x, d1, top), (x, d0, top)]
                      for x, d0, d1 in knots])

    course = [MOUTH, -3.05, (OUTSIDE-3.925)/.094-3.05, END]
    strip(m.stone, [(-6.98, .412, 6.687), (MOUTH, .412, 6.687)], -.052, .071)
    strip(m.stone, [(MOUTH,.358,INSIDE), (-.04,.282,INSIDE), (.001,-.03,INSIDE),
                    (WIDTH,-.03,INSIDE), (4.72,.24,INSIDE), (END,.24,INSIDE)], -.057, .071)
    strip(m.stone, [(x,far(x),far(x)+1.728) for x in course], -.041, .071)
    strip(m.setts, [(x,INSIDE,far(x)) for x in course], -.049, LEVEL)

    # Equal-radius tangents at the two corners, with a common centre for
    # the paired paint lines. The stone margin runs outside the darker slot.
    def edge(inset):
        radius = .514-inset
        cx = MOUTH+.514
        points = [(END, INSIDE+inset)]
        for cy, start in [(INSIDE+.514, -.5*pi), (OUTSIDE-.514, -pi)]:
            for i in range(9):
                a = start-i*pi/16
                points.append((cx+radius*cos(a), cy+radius*sin(a)))
        return points+[(x,far(x)-inset) for x in course[1:]]

    def band(role, offset, width, height):
        g.loft(role, [[(x, d, LEVEL-.006), (u, v, LEVEL-.006),
                       (u, v, height), (x, d, height)]
                      for (x,d), (u,v) in zip(edge(offset), edge(offset+width), strict=True)])

    # Continue the pavement right into the outside corners of both arcs.
    # The sett bed is rectangular, but the exposed opening must be round.
    for start in (0, 9):
        arc = edge(-.071)[1+start:10+start]
        corner = (MOUTH, INSIDE if start == 0 else OUTSIDE)
        g.loft(m.stone, [[(x,d,h) for x,d in [corner, *arc]] for h in (.033, .071)])

    band(m.granite, -.11, .134, .084)
    band(m.iron, .024, .044, .058)
    for offset in (.135, .261):
        band(m.paint, offset, .06, .062)
    for x in (-3.25, .884, 4.7, 9.22, 13.57):
        g.block(m.iron, x, x+.291, 1.405, 1.634, .066, .076)
        for i in range(7):
            u = x+.024+i*.038
            g.block(m.stain, u, u+.015, 1.414, 1.622, .074, .082)
    return g.link('kerbs_and_setts', bpy.data.collections[COLLECTIONS['SITE']])


def outdoor_tables(m):
    g = mesh('SITE')
    # Keep the through routes along both building lines. Leave a clear
    # frontal view across the lane to the original sash and fascia.
    for x in (-2.852, 6.34):
        y = (INSIDE+far(x))/2
        post(g, m.stain, x, y, [(LEVEL,.264), (.129,.29), (.587,.343), (1.026,.288)], 12)
        for height, radius in ((.194,.312), (.54,.354), (.906,.314)):
            post(g, m.iron, x, y, [(height,radius), (height+.038,radius)], 12)
        post(g, m.ash, x, y, [(1.017,.434), (1.073,.434)], 16)
        for side in (-1,1):
            xx = x+side*.751
            post(g, m.ash, xx, y, [(.734,.192), (.791,.192)], 10)
            for s in (-1, 1):
                for t in (-1, 1):
                    g.pipe(m.stain, [(xx+s*.151,y+t*.151,LEVEL), (xx+s*.101,y+t*.101,.736)], .028, 5)
                g.block(m.iron, xx-.144, xx+.144, y+s*.135-.014, y+s*.135+.014, .251, .281)
                g.block(m.iron, xx+s*.135-.014, xx+s*.135+.014, y-.148, y+.148, .254, .28)
    return g.link('barrel_tables', bpy.data.collections[COLLECTIONS['SITE']])


def check_wall():
    wall = bpy.data.objects[WALL]
    vertices = [wall.matrix_world @ v.co for v in wall.data.vertices]
    assert not wall.hide_render and len(vertices) == 4
    for base in (LEFT, RIGHT):
        for z in (0,17):
            assert min((p-base-UP*z).length for p in vertices) < .001
    assert 4.59 < WIDTH < 4.6


def fit(code):
    check_wall()
    found = {obj.name: obj for obj in bpy.data.collections[COLLECTIONS[code]].objects
             if obj.name.startswith(PARTS[code])}
    assert len(found) == (3 if code == 'CONTEXT' else 2), list(found)
    triangles = {}
    for name, obj in found.items():
        assert not obj.hide_render and not obj.hide_viewport
        triangles[name] = sum(len(face.vertices)-2 for face in obj.data.polygons)
        for v in obj.data.vertices:
            pt = obj.matrix_world @ v.co - LEFT
            u, d, z = pt.dot(AXIS), pt.dot(OUT), pt.z
            if code == 'CONTEXT':
                assert -.001 < u < WIDTH and 0 < d < 1.71 and .03 < z < 17, (name, u, d, z)
                assert d < 1.07 or z > 3.58, (name, u, d, z)
            else:
                assert -7 < u < 14.61 and -.04 < d < 6.76 and -.08 < z < 1.083, (name, u, d, z)
                if z > .09:
                    assert INSIDE+.58 < d < far(u)-.58, (name, u, d)
    return {'registeredWall': WALL, 'metres': round(WIDTH,4), 'triangles': triangles}


def component(code):
    if code == 'CONTEXT':
        m = coats()
        return [shopfront(m), upper_floors(m), fittings(m)]
    m = surfaces()
    return [roadway(m), outdoor_tables(m)]



def baseline():
    prior = read(BASE_PROOF/'building-refinement.json')
    opened = read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE) == BASE_SHA == prior['sourceModelSha256'] == opened['sourceModelSha256']
    assert opened['roomMembershipsProtected'] == 65
    for path, digest in REFERENCES.items():
        assert sha(ROOT/'data/collections'/path) == digest
    parcel = next(f for f in read(ROOT/'data/collections/streets/derived/buildings.geojson')['features']
                  if f['id'] == 'way/309646651')['properties']
    assert parcel['addr:housenumber'] == '2' and parcel['amenity'] == 'pub'
    return prior


def audit_path(code):
    return OUTPUT/('white-horse' if code == 'CONTEXT' else 'clements-lane')/'audit.json'


def build():
    prior = baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    update_scene()
    reports = []
    for code, collection in COLLECTIONS.items():
        objects = component(code)
        update_scene()
        audit = audit_path(code)
        native = audit.with_name('component.blend')
        native.parent.mkdir(parents=True, exist_ok=True)
        bpy.data.libraries.write(str(native), set(objects), compress=True, fake_user=True)
        added = {obj.name: object_fingerprint(obj) for obj in objects}
        materials = {mat.name: material_fingerprint(mat) for obj in objects for mat in obj.data.materials}
        write(audit, {'version':378, 'building':code, 'destinationCollection':collection,
                      'baselineSha256':BASE_SHA, 'componentPath':native.relative_to(ROOT).as_posix(),
                      'componentSha256':sha(native), 'archivedObjects':[], 'addedObjects':list(added),
                      'changedObjects':[], 'addedFingerprints':added, 'newMaterialGraphs':materials,
                      'sourceHashes':REFERENCES, 'sources':SOURCES, 'scope':SCOPE, 'fit':fit(code)})
        reports.append((code, audit.relative_to(ROOT).as_posix(), collection))
    integrate(base=BASE, destination=DESTINATION, proof=OUTPUT, baseline_proof=BASE_PROOF,
              reports=reports, version=378, scope=SCOPE)
    path = OUTPUT/'building-refinement.json'
    record = read(path)
    for key in ('libraryNativeViewRouting', 'librarySourceArchiveScene', 'retainedIndependentRooms'):
        record[key] = prior[key]
    write(path, record)


def verify_campus():
    from functools import partial
    prior = baseline()
    audits = {code: read(audit_path(code)) for code in COLLECTIONS}
    components = []
    for code, audit in audits.items():
        assert audit['sourceHashes'] == REFERENCES and audit['componentSha256'] == sha(ROOT/audit['componentPath'])
        components.append((code, SimpleNamespace(verify_fit=partial(fit, code)), None))
    verify_model_integration(BASE, BASE_SHA, DESTINATION, OUTPUT, components, audits,
                             protected_independent_rooms=prior['retainedIndependentRooms'])


if __name__ == '__main__':
    build()

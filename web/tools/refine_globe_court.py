"""Register Sheffield Street signs and the artwork tablet with the existing globe."""

from math import cos, radians, sin
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import ExteriorMesh, exterior_finish, raised_letters
from street_study import StreetStudy

BASE_SHA = 'aa09186947620d11ba15af8d2bf66e1da7f9d6a2c4cc6139571bab05e371be5e'
COLLECTIONS = {'SITE': '00_SITE', 'PEA': 'PEA_EXTERIOR'}
FOLDERS = {'SITE': 'artwork-setting', 'PEA': 'sheffield-signs'}
SCOPE = ('A shared globe orientation, sloped artwork tablet inside the five inlays, a removable red panel at two cycle hoops '
         'and a Sheffield Street nameplate on the Peacock Theatre return.')
SOURCES = {
    'artwork': 'https://www.lse.ac.uk/Events/arts-and-music/art-on-campus/art-on-campus',
    'dimensions': 'https://www.lse.ac.uk/news/latest-news-from-lse/03-mar-19/lse-unveils-new-sculpture-by-mark-wallinger',
    'square': 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=39',
    'photograph': 'User-supplied view from beside The World Turned Upside Down towards the Peacock Theatre return and SAW. No capture date supplied.',
    'limits': ('The tablet position, upper slope, lettering layout, wall panel, fittings and movable red screen are estimated. '
               'The title, artist and year identify the work and are not a transcription of the tablet. '
               'No photograph or personal information is included. The original 4m geometry, map and inlays are retained. Heading matches the previous online model.'),
}
CIRCLE = Vector((-48.9262, -20.3711, 0))
ORIGIN = Vector((-55.03704, -24.45089, 0))
ALONG = (Vector((-59.14959, -14.55316, 0)) - ORIGIN).normalized()
OUT = Vector((ALONG.y, -ALONG.x, 0))
UP = Vector((0, 0, 1))
GLOBE = 'SITE_NEXT_Globe_India_green'
ORIENTED = 'GlobeCourt_cartography'
TURN = Matrix.Rotation(radians(-60), 3, 'Z')
INLAYS = 'SITE_V114_Globe_concentric_inlays'
RACKS = 'SHEFFIELD263_Five_U_cycle_stands'
PREFIX = 'GlobeCourt_'


def metalwork(code):
    def paint(name, rgb, roughness, metal=0):
        return exterior_finish(name, rgb, roughness, metal, prefix=PREFIX + code + '_')

    return SimpleNamespace(
        rim=paint('graphite', (.042, .053, .064), .52, .36),
        steel=paint('brushed_metal', (.40, .425, .438), .36, .52),
        ink=paint('charcoal', (.011, .013, .017), .47),
        enamel=paint('enamel', (.828, .803, .717), .37, .12),
        red=paint('vermilion', (.596, .009, .018), .39, .12),
    )


def street_name(m):
    def project(p):
        x, d, z = p
        return ORIGIN + ALONG*x + OUT*d + UP*z

    g = ExteriorMesh(project, PREFIX)
    # Thin rolled edge and enamel face. Keep both clear of the vertical stone joints.
    x = 1.62
    g.block(m.rim, x-.571, x+.571, -.004, .023, 3.679, 4.146)
    g.block(m.enamel, x-.561, x+.561, .023, .032, 3.689, 4.136)
    raised_letters(g, m.ink, 'SHEFFIELD', x, .033, 4.029, .961, .145)
    raised_letters(g, m.ink, 'STREET', x-.141, .033, 3.804, .682, .144)
    raised_letters(g, m.red, 'WC2', x+.369, .033, 3.780, .208, .091)
    for u in (x-.529, x+.529):
        for z in (3.723, 4.102):
            g.pipe(m.steel, [(u,.032,z), (u,.038,z)], .010, 8)

    # Keep the smaller panel below the sign free of unverified copy.
    g.block(m.rim, x-.492, x+.423, -.004, .032, 2.137, 2.958)
    g.block(m.steel, x-.477, x+.408, .032, .054, 2.151, 2.944)
    g.block(m.enamel, x-.459, x+.390, .054, .057, 2.170, 2.925)
    return g.link('Sheffield_Street', bpy.data.collections[COLLECTIONS['PEA']])


def artwork_tablet(m):
    angle = radians(-55)
    radial = Vector((cos(angle), sin(angle), 0))
    right = UP.cross(radial)
    # The engraved face slopes back into the circle. The camera sees its low edge first.
    slope = radians(13)
    normal = UP*cos(slope) + radial*sin(slope)
    uphill = normal.cross(right)
    top = CIRCLE + radial*2.43 + UP*.102
    def project(p):
        x, d, z = p
        return top + right*x + normal*d + uphill*z

    g = ExteriorMesh(project, PREFIX)
    # Wedge lands on the Yorkstone, inside the smallest 3.008m ring.
    def foot(x, z):
        d = (.050 - project((x, 0, z)).z) / normal.z
        return (x, d, z)
    g.loft(m.rim, [[foot(x,-.144),foot(x,.144),(x,-.012,.144),(x,-.012,-.144)] for x in (-.224, .224)])
    g.block(m.steel, -.225,.225, -.012,0, -.145,.145)
    g.block(m.rim, -.216,.216, 0,.003, -.136,.136)
    raised_letters(g, m.enamel, 'MARK WALLINGER', 0, .004, .066, .268, .025)
    raised_letters(g, m.enamel, 'THE WORLD TURNED', 0, .004, .017, .332, .024)
    raised_letters(g, m.enamel, 'UPSIDE DOWN', 0, .004, -.019, .222, .024)
    raised_letters(g, m.steel, '2019', 0, .004, -.083, .067, .021)
    for x in (-.198, .198):
        for z in (-.118, .118):
            g.pipe(m.steel, [(x,.003,z), (x,.005,z)], .006, 8)
    return g.link('artwork_tablet', bpy.data.collections[COLLECTIONS['SITE']])


def rack_cover(m):
    # The first two existing 680mm hoops are 1.05m apart. Attach to their
    # outside legs and leave the other three free, as seen from the globe.
    midpoint = Vector((-54.59, -23.01414, 0))
    g = ExteriorMesh(lambda p: midpoint + Vector((p[1], p[0], p[2])), PREFIX)
    g.block(m.red, -.626,.626, -.019,0, .173,.837)
    g.block(m.red, -.626,.626, -.152,0, .837,.858)
    for u in (-.525, .525):
        for z in (.248, .662):
            g.block(m.steel, u-.021,u+.021, -.033,-.019, z-.041,z+.041)
            g.pipe(m.steel, [(u,0,z),(u,.006,z)], .012, 8)
    # Only the university mark is represented. Small copy is unresolved.
    raised_letters(g, m.enamel, 'LSE', 0,.002,.515,.142,.096)
    return g.link('cycle_rail_panel', bpy.data.collections[COLLECTIONS['SITE']])


def orient_globe():
    # The old viewer turned this mesh after loading. Bake the same azimuth
    # here so the sculpture is identical in Cycles, GLB and all web views.
    source = bpy.data.objects[GLOBE]
    assert (source.location - CIRCLE - UP*2.05).length < .0001
    assert source.rotation_mode == 'XYZ' and not source.parent
    globe = source.copy()
    globe.data = source.data.copy()
    globe.name = globe.data.name = ORIENTED
    globe.rotation_euler.z -= radians(60)
    globe['originalObject'] = source.name
    globe['headingBasis'] = 'Sheffield Street photographic alignment. Estimated.'
    bpy.data.collections[COLLECTIONS['SITE']].objects.link(globe)
    source.hide_render = True
    return globe


def component(code):
    m = metalwork(code)
    return [street_name(m)] if code == 'PEA' else [orient_globe(), artwork_tablet(m), rack_cover(m)]


def vertices(obj):
    return [obj.matrix_world @ p.co for p in obj.data.vertices]


def fit(code):
    added = {obj.name: obj for obj in bpy.data.collections[COLLECTIONS[code]].objects
             if obj.name.startswith(PREFIX)}
    assert len(added) == (1 if code == 'PEA' else 3)
    counts = {}
    for name, obj in added.items():
        assert not obj.hide_render and not obj.hide_viewport
        counts[name] = sum(len(poly.vertices) - 2 for poly in obj.data.polygons)
        if name == PREFIX + 'Sheffield_Street':
            for p in vertices(obj):
                u, d = (p - ORIGIN).dot(ALONG), (p - ORIGIN).dot(OUT)
                assert 1 < u < 2.23 and -.006 < d < .061 and 2.12 < p.z < 4.16
            wall = bpy.data.objects['PEA352_concrete_panel']
            assert min((Vector((p.x, p.y, 0)) - ORIGIN).length for p in vertices(wall)) < .001
        elif name == ORIENTED:
            source = bpy.data.objects[GLOBE]
            assert source.hide_render and list(source.data.materials) == list(obj.data.materials)
            original = vertices(source)
            transformed = vertices(obj)
            assert len(original) == len(transformed)
            assert max((a - CIRCLE - TURN @ (b - CIRCLE)).length
                       for a, b in zip(transformed, original, strict=True)) < .0001
        elif name == PREFIX + 'artwork_tablet':
            globe = vertices(bpy.data.objects[GLOBE])
            assert all(abs((p - CIRCLE - UP*2.05).length - 2) < .002 for p in globe)
            ring = min((p - CIRCLE).length for p in vertices(bpy.data.objects[INLAYS]))
            assert 3 < ring < 3.02
            assert all(2.23 < (p - CIRCLE).length < ring - .36 and .049 < p.z < .148 for p in vertices(obj))
        else:
            assert name == PREFIX + 'cycle_rail_panel'
            rack = vertices(bpy.data.objects[RACKS])
            assert abs(max(p.x for p in rack) + 54.61155) < .001
            for p in vertices(obj):
                assert -54.75 < p.x < -54.57 and -23.66 < p.y < -22.37 and .17 < p.z < .86
                assert (p - CIRCLE).length > 5.6
    return {'triangles': counts, 'anchor': 'PEA352_concrete_panel' if code == 'PEA' else INLAYS}


study = StreetStudy(379, BASE_SHA, SCOPE, SOURCES, {}, COLLECTIONS, FOLDERS, component, fit,
                    replacements={ORIENTED: GLOBE})


if __name__ == '__main__':
    study.build()

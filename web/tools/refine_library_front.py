"""Fit the entrance fittings and flower box on the Library's Watkins Plaza front."""

from math import cos, sin, tau
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from facade_geometry import ExteriorMesh, exterior_finish, raised_letters
from street_study import StreetStudy

BASE_SHA = 'd60b3aa95575cdbfb8fd68e9fb3581451e6ff33216ae691b9faffda0dfbb4448'
COLLECTION = 'LRB_EXTERIOR'
PREFIX = 'WatkinsLibrary_'
SCOPE = ('Library Gallery window graphic, jamb notices, door manifestations, a rainwater pipe '
         'and a planted sill alongside the existing five-leaf entrance.')
SOURCES = {
    'front': 'https://unsplash.com/photos/lse-library-entrance-with-glass-doors-3WV1exEnfck',
    'street': 'https://www.flickr.com/photos/199177136@N04/55587234361/',
    'gallery': 'https://www.lse.ac.uk/library/whats-on/exhibitions',
    'reference': 'MChe Lee, published 22 September 2026. Date of capture unknown. '
                 'LSE Students’ Union, Welcome 2026 photographs. Position calibrated to the 2025 southwest elevation.',
    'limits': 'The exhibition graphic, opening hours and directory copy are not transcribed. '
              'Panel depths, planting, small fittings and seasonal details are illustrative.',
}

# Station 11.52549 on the first edge of the registered LRB258 elevation.
ORIGIN = Vector((33.98667048, 8.98161177, 0))
ALONG = Vector((.7612704635, -.6484344602, 0))
OUT = Vector((ALONG.y, -ALONG.x, 0))
UP = Vector((0, 0, 1))


def station(p):
    return ORIGIN + ALONG*p[0] + OUT*p[1] + UP*p[2]


def join(g, name):
    return g.link(name, bpy.data.collections[COLLECTION])


def finishes():
    def paint(role, rgb, rough=.62, metal=0):
        return exterior_finish(role, rgb, rough, metal, prefix=PREFIX)
    return SimpleNamespace(
        charcoal=paint('powdercoat', (.030, .037, .048), .39, .24),
        steel=paint('nickel', (.35, .37, .38), .42, .42),
        cream=paint('parchment', (.82, .795, .701)),
        frost=paint('frosted_film', (.63, .694, .672), .36),
        red=paint('oxblood', (.43, .012, .024), .40),
        gold=paint('saffron', (.826, .548, .128)),
        leaf=paint('ivy', (.018, .067, .026), .90),
        sprout=paint('leaves', (.083, .169, .041), .85),
        petals=paint('blossom', (.553, .045, .127), .75),
    )


def gallery_window(m):
    # Film sits on the lower light immediately left of the entrance.
    g = ExteriorMesh(station, PREFIX)
    g.block(m.cream, -6.538, -4.852, .119, .124, .745, 1.635)
    g.block(m.gold, -5.208, -4.852, .124, .127, .745, 1.635)
    g.loft(m.gold, [[(-5.456,d,.745),(-5.208,d,.745),(-5.208,d,1.635)] for d in (.124,.127)])
    raised_letters(g, m.red, 'Library Gallery', -5.883, .131, 1.428, 1.046, .123)
    g.loft(m.red, [[(-5.306,d,1.367),(-5.218,d,1.426),(-5.306,d,1.485)] for d in (.127,.134)])
    # Two ranks of original silhouettes suggest the archival group portrait.
    # Keep each shape on its own layer to avoid flicker on the shallow film.
    for row, count in enumerate((12,10)):
        for i in range(count):
            x = -6.434 + 1.171*i/(count-1)
            bottom = .851 if row else .956
            d = .128 + row*.006 + .002*(i%2)
            y = 1.156 + .043*sin(2*i+row) - .11*row
            r = .029 + .005*cos(i*1.36)
            suit = m.charcoal if (i+row*2)%4 else m.steel
            coat = [(x-.065,bottom),(x+.065,bottom),(x+.058,y-.047),
                    (x+.019,y-.021),(x-.021,y-.021),(x-.057,y-.044)]
            g.loft(suit,[[(u,t,v) for u,v in coat] for t in (d,d+.0015)])
            g.pipe(m.steel if i%3 else m.charcoal,[(x,d,y),(x,d+.0015,y)],r,7)
            if i%3:
                g.block(suit,x-1.28*r,x+1.28*r,d+.0015,d+.003,y+.012,y+.023)
    g.block(m.charcoal,-6.52,-4.88,.128,.132,.797,.828)
    return join(g, 'Gallery')


def jambs(m):
    g = ExteriorMesh(station, PREFIX)
    # Projecting LSE flag, black information case and lower map frame.
    g.block(m.steel,-4.397,-4.07,.096,.159,1.823,2.128)
    g.block(m.red,-4.388,-4.278,.159,.165,2.005,2.116)
    raised_letters(g,m.cream,'LSE',-4.333,.167,2.060,.076,.069)
    g.block(m.charcoal,-4.027,-3.402,.096,.188,1.503,2.184)
    g.block(m.frost,-3.971,-3.458,.188,.192,1.613,2.127)
    g.block(m.steel,-4.011,-3.362,.096,.137,.835,1.482)
    g.block(m.cream,-3.975,-3.398,.137,.140,.873,1.444)
    for x,z,w,h in [(-3.95,1.208,.24,.20),(-3.680,1.268,.26,.136),
                    (-3.936,.91,.185,.24),(-3.712,.91,.271,.29)]:
        g.block(m.steel,x,x+w,.14,.144,z,z+h)
    g.block(m.red,-3.737,-3.687,.144,.148,1.137,1.187)
    # The plaque to the right sits behind the retained ground planter.
    g.block(m.steel,3.072,3.612,.096,.132,1.04,1.415)
    g.block(m.red,3.098,3.586,.132,.135,1.296,1.397)
    return join(g, 'Cases')


def door_film(m):
    g = ExteriorMesh(station, PREFIX)
    for x in (-2.176,-1.140,1.073,2.134):
        g.block(m.frost,x-.097,x+.097,.119,.124,1.405,1.621)
        g.block(m.steel,x-.057,x+.057,.124,.127,1.555,1.565)
    g.block(m.frost,-.405,-.284,.119,.124,1.331,1.626)
    g.block(m.frost,-.405,-.284,.119,.124,1.167,1.286)
    return join(g, 'Door_film')


def greenery(m):
    g = ExteriorMesh(station, PREFIX)
    # Clip the trough to the first upper pane and bear it on the projecting sill.
    g.block(m.charcoal,4.886,6.299,.158,.370,5.797,5.976)
    g.block(m.charcoal,4.869,6.316,.146,.387,5.974,6.005)
    def cluster(material,x,d,z,r,h):
        sides = 5
        ring = [(x+r*cos(tau*i/sides), d+r*sin(tau*i/sides), z) for i in range(sides)]
        faces = [(i,(i+1)%sides,5) for i in range(sides)]
        faces.extend([((i+1)%sides,i,6) for i in range(sides)])
        g.solid(material,ring+[(x,d,z+h),(x,d,z-h)],faces)
    for i in range(19):
        x=4.898+.076*i
        t=i*2.396
        z=6.096+.049*sin(t)+.017*cos(2.61*i)
        d=.338+.048*cos(t)
        cluster(m.sprout if i%3 else m.leaf,x,d,z,.114,.136)
        if i%4:
            cluster(m.leaf,x+.006,.421,z-.115,.087,.139)
        for k in range(4):
            a = i*.93+k*2.4
            u = x+.053*cos(a)
            h = z+.072*sin(a)
            cluster(m.sprout if k%2 else m.leaf,u,.43+.022*sin(a),h-.063,.046,.057)
            if k != 1 and cos(t)+sin(k*1.3) > -.22:
                cluster(m.petals,u+.019,.46-.045*cos(a),h+.015,.025,.022)
    return join(g, 'Sill')


def rainwater_pipe(m):
    # The masonry belt ends at x=4.055. Run in the recessed strip beyond
    # its edge, just outside every window, from the ramp to the parapet.
    g = ExteriorMesh(station, PREFIX)
    x = 4.139
    g.block(m.charcoal,x-.047,x+.047,.148,.229,.169,20.105)
    g.block(m.charcoal,x-.068,x+.068,.097,.245,.158,.31)
    g.block(m.charcoal,x-.071,x+.071,.097,.255,20.10,20.211)
    for z in (.67,2.069,4.381,5.73,7.22,8.902,10.26,12.41,14.35,16.16,18.22,19.82):
        g.block(m.steel,x-.058,x+.058,.096,.244,z,z+.028)
    return join(g, 'Downpipe')


def component(code):
    assert code == 'LRB'
    m = finishes()
    return [gallery_window(m), jambs(m), door_film(m), greenery(m), rainwater_pipe(m)]


def fit(code):
    limits = {
        'Gallery': (-6.56,-4.83, .118,.144,.73,1.65),
        'Cases': (-4.40,3.63,.094,.194,.83,2.20),
        'Door_film': (-2.55,2.55,.118,.129,1.15,1.63),
        'Sill': (4.75,6.42,.13,.54,5.78,6.31),
        'Downpipe': (4.06,4.22,.095,.26,.15,20.23),
    }
    portal = bpy.data.objects['LRB291_Watkins_five_leaves_and_transom_glazing']
    glass = [portal.matrix_world @ v.co for v in portal.data.vertices]
    assert all(abs((p-ORIGIN).dot(OUT)-.12)<.0001 for p in glass)
    door_extents = sorted((p-ORIGIN).dot(ALONG) for p in glass if p.z<.50)
    assert len(door_extents)==10
    counts = {}
    for part, (x0,x1,d0,d1,z0,z1) in limits.items():
        obj = bpy.data.collections[COLLECTION].objects[PREFIX+part]
        assert not obj.hide_render and not obj.hide_viewport
        for v in obj.data.vertices:
            p = obj.matrix_world @ v.co - ORIGIN
            x,d,z = p.dot(ALONG),p.dot(OUT),p.z
            assert x0<x<x1 and d0<d<d1 and z0<z<z1, (part,x,d,z)
            if part=='Cases':
                assert abs(x)>2.74
            if part=='Door_film':
                assert any(a<x<b for a,b in zip(door_extents[::2],door_extents[1::2]))
        counts[part] = sum(len(f.vertices)-2 for f in obj.data.polygons)
    assert sum(counts.values()) < 4900
    return {'triangles': counts, 'doorLights': len(door_extents)//2}


study = StreetStudy(380, BASE_SHA, SCOPE, SOURCES, {}, {'LRB': COLLECTION},
                    {'LRB':'watkins-library'}, component, fit)


if __name__ == '__main__':
    study.build()

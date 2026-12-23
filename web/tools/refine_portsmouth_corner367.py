"""George IV and Lincoln Chambers, seen from the Portsmouth Street footway.

All dimensions are metres. Fittings are shallow street-visible studies in the
mapped footprints. The higher-detail, independently measured rooms stay separate.
"""
import hashlib
import random
import sys
from math import atan2, cos, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'web/tools'))
from build_george_iv_beavers_retreat304 import turned
from build_george_iv_frontage304 import registered_elevations, SOURCE
from integrate_campus284 import read
from refine_campus_entrances363 import EntranceEdition, UP, build, verify as check_edition
from refine_portsmouth_shops366 import Storefront, Canvas

PUB = read(SOURCE)
ENTRY = read(ROOT/'data/collections/lincoln-entry303/sources.json')
VOLUNTEER = read(ROOT/'data/collections/lch-volunteer315/sources.json')


def display_panels():
    """One original 384x192 map for the gantry, hanging boards and their reverse faces."""
    panel = Canvas(384,192,'2c1e1b')
    rng = random.Random(28)
    p = panel.rect
    # Four rows of bottles within the timber arches. Keep the number of
    # materials and triangles independent of the number of bottles.
    for bay in range(3):
        x0 = 4 + bay*84
        p(x0,4,79,184,'65422a')
        for row in range(4):
            y = 8+row*45
            p(x0+3,y,73,41,'281d19')
            p(x0+3,y+38,73,3,'e2b26c')
            p(x0+4,y-2,72,2,'b68440')
            for i in range(9):
                x = x0+5+8*i
                colour = rng.choice(['91471e','6c6824','a5662e','275249','656766','7b2916'])
                h = rng.randint(14,23)
                p(x,y,6,h,colour)
                p(x+2,y+h,2,7,colour)
                p(x+2,y+h+6,2,2,'c9a153')
                p(x,y+3,6,8,rng.choice(['dfba79','822f28','cbc5a1','1c2028']))
                p(x+1,y+1,1,h-2,'ffe9c5',.33)
    # An illustrative painted bust. Both faces of each board use this panel.
    p(257,1,125,190,'121516')
    p(262,6,115,180,'b49559')
    p(264,8,111,176,'24272d')
    for x,y,w,h,ink in [(320,108,45,62,'41404b'),(320,62,43,27,'1b1f2b'),
                        (315,127,26,35,'a5a097'),(309,114,18,28,'c98f60'),
                        (302,114,15,6,'d6a47a'),(310,87,12,9,'efe9cf')]:
        for j in range(-h+1,h):
            r = int(w*(1-(j/h)**2)**.5)
            p(x-r,y+j,2*r,1,ink)
    for j in range(46):
        p(289+j,86-j,12,1,'a72d1b')
    p(295,119,10,3,'402820')
    p(273,24,94,2,'c0a366')
    p(292,16,57,2,'dbc48f')
    return panel.png()


class StreetRoom(Storefront):
    def beam(self, key, a, b, size):
        self.tube(key,key,self.point(*a),self.point(*b),size)

    def post(self, key, x, y, profile, sides=6):
        center = self.point(x,y,0)
        turned(self,key,key,center.x,center.y,profile,sides)


class George(StreetRoom):
    code = 'GIV'
    archive = ('GIV305_pub_glazing','GIV304_window_depth_backing')
    evidence = {e['path']:e['url'] for e in PUB['evidence']}
    references = ('https://blogs.lse.ac.uk/lsehistory/2025/05/13/tariff-reform-and-cocktails-george-iv-pubs-archive-inspired-artwork/',)
    limits = ('The LSESU photograph records the approach from Marshall in September 2026. '
              'Corner furniture, pavement widths, street post positions, board artwork and lighting '
              'are estimates. The separate ground-bar and upstairs room studies are unchanged.')

    def __init__(self, version):
        super().__init__(version)
        self.ring,self.faces,_ = registered_elevations(PUB)
        self.face(1)

    def face(self, i):
        edge = self.faces[i]
        self.origin = edge.start.copy()
        if i==1:
            self.origin += edge.axis*(edge.length/2)
        self.u,self.v = edge.axis,-edge.outward
        self.angle = edge.angle

    def fitout(self):
        # The chamfer axis runs to the viewer's left. Its normal points
        # *out* of the pub. Local depth towards the bar is positive.
        self.face(1)
        p = self.panel
        self.prism('oak','oak',self.ring,.030,.047)
        self.prism('ceiling','ceiling',self.ring,3.588,.121)
        p('panel',-6.35,6.31,7.28,7.41,.076,3.61)
        p('gantry',-3.48,1.51,7.186,7.29,.876,3.13)
        for x in (-3.49,-1.84,-.17,1.51):
            p('oak',x-.037,x+.037,7.10,7.22,.76,3.19)
        # Horseshoe end of the counter and brass foot rail.
        for top,z,h,key in ((.0,.077,.99,'panel'),(.069,1.064,.071,'oak')):
            front = [(-3.65-top,6.22),(-3.26-top,5.67-top),(1.28+top,5.67-top),
                     (1.72+top,6.22),(1.72+top,6.56),(-3.65-top,6.56)]
            self.prism(key,key,[self.point(x,y,0).xy for x,y in front],z,h)
        p('brass',-3.12,1.32,5.56,5.608,.273,.316)
        for x in (-2.23,-1.96,-1.69,-1.42):
            p('brass',x,x+.052,6.07,6.13,1.135,1.52)
        # The corner banquette and its column are visible from both streets.
        p('mustard',-1.134,1.134,.169,.653,.091,.521)
        p('mustard',-1.134,1.134,.145,.295,.507,1.074)
        for x in (-.75,-.374,0,.374,.75):
            p('welt',x-.009,x+.009,.292,.303,.539,1.061)
        self.post('panel',-.86,2.81,[(.077,.197),(.28,.197),(.34,.139),(3.29,.139),
                                    (3.48,.251),(3.59,.251)],8)
        for x,y in ((.41,1.08),(2.208,2.237),(-2.169,2.288)):
            # Check each rotated corner against both side walls and the
            # chamfer. The table centre alone can clear a splayed opening.
            for side in self.faces[:3]:
                for dx in (-.368,.368):
                    for dy in (-.327,.327):
                        corner = self.point(x+dx,y+dy,.828)
                        assert (side.start-corner).dot(side.outward) > .12
            self.post('iron',x,y,[(.077,.212),(.126,.212),(.137,.061),(.79,.061)],5)
            p('oak',x-.368,x+.368,y-.327,y+.327,.768,.828)
        self.post('oak',.39,3.42,[(.077,.337),(.542,.413),(1.098,.35)],8)
        self.post('panel',.39,3.42,[(1.097,.47),(1.166,.47)],8)
        for i,(x,y) in enumerate(((-.30,3.57),(.73,2.84),(.98,3.94),(2.46,2.91),(-2.46,2.86))):
            h = .738 if i<3 else .464
            self.post('iron',x,y,[(.077,.144),(h,.098)],5)
            self.post(('mustard','sage')[i%2],x,y,[(h,.186),(h+.083,.186)],7)
        for x,y in ((.18,.872),(-2.169,2.288),(2.208,2.237),(-.19,5.94)):
            p('brass',x-.012,x+.012,y-.012,y+.012,2.81,3.59)
            self.post('opal',x,y,[(2.603,.056),(2.69,.124),(2.797,.097),(2.843,.042)],6)

    def street(self):
        self.face(2)
        p = self.panel
        # Join the Portland stone base to the existing street courses. This
        # infill covers the bare datum, including the triangular return.
        kerb=[(-1.10,-1.273),(9.05,-1.23),(8.966,.014),(-.32,.014)]
        self.prism('slab','slab',[self.point(x,y,0).xy for x,y in kerb],-.055,.11)
        p('edge',-1.13,9.048,-1.285,-1.177,.024,.064)
        for i in range(11):
            x=.02+i*.816
            p('stone',x,x+.808,-1.17,-.605,.054,.061)
            p('stone',x,x+.808,-.596,-.012,.054,.061)
        for x in (3.39,7.809):
            p('step',x-.862,x+.862,-.281,-.004,.058,.078)
        for i in range(3):
            x=-.864+i*.946
            self.post('iron',x,-1.094,[(.049,.092),(.184,.085),(.223,.063),(.873,.063),
                                       (.931,.079),(.98,.037)],6)
            self.post('collar',x,-1.094,[(.788,.065),(.84,.065)],6)
        for y in (-1.906,-1.798):
            p('line',-.93,9.022,y-.024,y+.024,.024,.029)

    def signs(self):
        # Twin projecting inn signs on the public elevations, with a separate
        # wrought-iron bracket above the ground-floor cornice.
        p = self.panel
        self.face(1)
        p('iron',-.027,.027,-.674,.013,4.895,4.948)
        self.post('iron',0,-.574,[(4.793,.149),(4.929,.046)],5)
        self.post('opal',0,-.574,[(4.56,.074),(4.81,.124)],5)
        for side,x in ((0,.524),(2,8.564)):
            self.face(side)
            p('iron',x-.036,x+.036,-1.068,.02,5.822,5.88)
            p('iron',x-.024,x+.024,-.673,.01,5.611,5.654)
            p('board',x-.043,x+.043,-.999,-.206,4.534,5.589)
            for y in (-.852,-.351):
                p('iron',x-.016,x+.016,y-.016,y+.016,5.578,5.832)

    def build(self):
        self.glass_finish('alehouse_glass',.272)
        panes = self.replace_finish(0,'window','alehouse_glass')
        panes.visible_shadow = False
        self.painted('gantry',display_panels(),'Indicative back-bar and twin hanging panels')
        self.materials['board'] = self.materials['gantry']
        for key,rgb in {'oak':(.268,.122,.049),'panel':(.083,.043,.025),'ceiling':(.364,.289,.207),
                        'iron':(.024,.025,.026),'mustard':(.572,.362,.057),'welt':(.367,.201,.027),
                        'sage':(.165,.271,.178),'slab':(.248,.24,.229),'stone':(.418,.404,.383),
                        'edge':(.352,.34,.306),'step':(.475,.432,.359),'line':(.634,.508,.197),
                        'collar':(.68,.676,.624)}.items():
            self.finish_material(key,rgb)
        self.finish_material('opal',(1.,.776,.416),light=3.1)
        self.finish_material('brass',(.424,.287,.104),.33,.49)
        self.fitout()
        self.street()
        self.signs()
        objs = self.finish()
        for obj in objs:
            if obj.name not in (self.prefix+'board',self.prefix+'gantry'):
                continue
            mesh = obj.data
            for j,face in enumerate(mesh.polygons):
                a = j%6
                if obj.name.endswith('board') and a in (4,5):
                    self.uv_box(mesh,face,.673,.994,.01,.99,2 if a==4 else 1)
                elif obj.name.endswith('gantry') and a in (2,3):
                    self.uv_box(mesh,face,.005,.659,.01,.99,2 if a==3 else 1)
                else:
                    self.uv_box(mesh,face,0,.003,0,.003)
        return [panes,*objs]

    def verify_fit(self):
        self.face(1)
        assert len(bpy.data.objects[self.prefix+'window'].data.vertices)==272
        assert bpy.data.objects['GIV304_window_depth_backing'].hide_render
        assert abs(self.distance('window',.38,-.85,1.52,self.v)-.953)<.001
        assert abs(self.distance('mustard',.38,.20,1.52,-UP)-.446)<.001
        assert abs(self.distance('gantry',.19,1,1.6,self.v)-6.186)<.001
        assert abs(self.distance('oak',.11,2,1.26,-UP)-1.183)<.001
        self.face(2)
        for x in (3.39,7.809):
            assert abs(self.distance('step',x,-.2,1,-UP)-.922)<.001
        for i in range(11):
            assert abs(self.distance('stone',.4+.816*i,-.78,.72,-UP)-.659)<.001
        return dict(retainedTriangles=self.retained(('window',)),apertures=8,
                    map=self.check_image('gantry',display_panels()),thresholds=2,
                    footwayRows=2,streetPosts=3,projectingBoards=2)


def shop_displays():
    # Shelf, pinboard and folded garment artwork at window scale.
    panel = Canvas(384,192,'313f41')
    p = panel.rect
    rng = random.Random(315)
    ink = ['a43433','ebdec3','b96242','ce923c','21695c','9db794','354659']
    # Four shelves of pamphlets and small storage boxes.
    for row in range(4):
        y = row*47+4
        p(3,y,136,44,'9fa891')
        x = 9
        for i in range(10):
            w = rng.randrange(4,10)
            h = rng.randrange(20,37)
            p(x,y,w,h,rng.choice(ink))
            p(x+1,y+h-7,w-2,4,'fff8e6')
            x += w+1
        p(94,y,36,24,'c7a578')
        p(93,y+22,38,4,'e3cda1')
        p(104,y+12,16,6,'513932')
    # Volunteer noticeboard with pinned leaflets. No copied text.
    p(143,2,104,188,'155c51')
    p(149,11,92,170,'357a6f')
    for i in range(3):
        for j in range(3):
            x,y = 153+29*i,18+j*54+rng.randrange(5)
            p(x,y,25,43,'eee6cf')
            p(x+2,y+16,21,24,rng.choice(ink))
            p(x+4,y+24,13,4,'f7eee3')
            p(x+2,y+5,17,2,'624435')
            p(x+2,y+10,21,2,'624435')
    for row in range(4):
        y = 4+row*46
        p(252,y,129,45,'998777')
        for j in range(5):
            for i in range(4):
                x = 256+j*25+rng.randrange(2)
                p(x,y+8*i,20,8,ink[(j+row+i//3)%len(ink)])
                p(x+2,y+8*i+6,16,1,'eee7d8',.53)
    return panel.png()


class Chambers(StreetRoom):
    """Use the retained checkerboard saddle as the survey datum."""
    code = 'LCH'
    archive = (
        'LCH203_retained_GLASS181_LCH_NEXT_GLAZING149_front_windows',
        'GLASS181_LCH_NEXT_GLAZING149_porch_fanlights',
        'GLASS181_LCH_NEXT_GLAZING149_porch_lights',
        'LCH_D5_door_stile_wood','LCH_D5_door_rail_wood','LCH_D5_raised_door_panel_wood',
        'LCH_D5_panel_bead_wood_dark','LCH_D5_door_brass_pull_gold',
        'LCH_D5_letter_plate_gold','LCH_NEXT_lower_timber_backing',
    )
    evidence = {i['path']:i['url'] for i in ENTRY['photographs']+VOLUNTEER['evidence']}
    references = (ENTRY['surveyPage'],
                  'https://info.lse.ac.uk/current-students/estates-division/Assets/Documents/26-0096-Facilities-Guide-2026-27-high-res.PDF#page=69',
                  'https://blogs.lse.ac.uk/vcb/2026/09/17/welcome-to-lse-start-your-volunteering-journey-with-us/',
                  'https://blogs.lse.ac.uk/vcb/2025/05/08/introducing-the-new-lse-volunteer-centre-home/')
    limits = ('The centre opening follows the 99 cm survey. The left shop entry is depicted open. '
              'Display stock, the turnover of seasonal items, interior lighting, counter position, '
              'and depths behind the windows are illustrative. Only the visible upper flight is included.')

    def portal(self):
        s = bpy.data.objects['LCH_D5_door_saddle_gold']
        pts = [s.matrix_world@v.co for v in s.data.vertices]
        self.origin = sum(pts,Vector())/len(pts)
        self.origin.z = 0
        span = max((pts[e.vertices[1]]-pts[e.vertices[0]] for e in s.data.edges),key=lambda v:v.length)
        assert abs(span.length-1.58)<.002
        self.u = (span if span.x<0 else -span).normalized()
        self.v = UP.cross(self.u)
        self.angle = atan2(self.u.y,self.u.x)

    def joinery(self):
        self.portal()
        p = self.panel
        # The single manual door sits between two fixed sidelights.
        for sign in (-1,1):
            x = sign*.527
            p('mahogany',x-.032,x+.032,-.031,.089,.116,2.58)
            a,b = sorted((sign*.56,sign*.732))
            p('mahogany',a,b,.016,.066,.115,1.047)
            p('door_glass',a,b,.035,.055,1.047,2.595)
        for x in (-.459,0,.459):
            p('mahogany',x-.031,x+.031,-.022,.055,.114,2.223)
        for z,h in ((.115,.131),(1.034,.095),(2.145,.08),(2.54,.052)):
            p('mahogany',-.495,.495,-.031,.056,z,z+h)
        p('panel',-.483,.483,.012,.063,.22,1.056)
        for x in (-.234,.234):
            p('mahogany',x-.189,x+.189,-.014,.016,.293,.965)
            p('door_glass',x-.204,x+.204,.021,.043,1.112,2.157)
        p('door_glass',-.489,.489,.026,.042,2.225,2.551)
        p('brass',-.168,.168,-.052,-.012,.854,.909)
        p('brass',.392,.446,-.071,-.016,.889,1.246)
        p('ivory',-.793,.793,.159,.179,2.645,3.492)
        p('light',-.112,.112,-.792,-.649,3.508,3.534)
        # Keep the two photographed arch jambs. The left leaf is open into
        # the centre, the right leaf faces the shop window return.
        self.origin = self.point(1.09,-.105,0)
        self.u = (self.u*.669-self.v).normalized()
        self.v = UP.cross(self.u)
        self.angle = atan2(self.u.y,self.u.x)
        p('mahogany',-.015,1.169,-.024,.054,.08,1.243)
        for x in (.018,.58,1.144):
            p('mahogany',x-.035,x+.035,-.021,.042,1.208,2.635)
        p('door_glass',.038,1.139,.019,.039,1.223,2.622)
        for x in (.063,.62):
            p('panel',x,x+.483,-.034,-.018,.212,1.155)
        self.portal()

    def stairs(self):
        # Match the first nine risers of the separate access study.
        p = self.panel
        for x in (-.978,.978):
            p('lining',x-.048,x+.048,.122,4.03,.071,3.54)
        p('lining',-.96,.96,3.98,4.04,.055,3.542)
        p('tile',-.947,.948,.099,1.216,.065,.115)
        p('landing',-.012,.912,1.18,3.96,.078,.114)
        for i in range(9):
            z = .115+(i+1)*.173
            y = 1.215+i*.26
            p('tread',-.942,-.008,y,y+.261,.085,z)
            p('brass',-.932,-.021,y-.012,y+.022,z-.033,z+.002)
        self.beam('rail',(-.045,1.214,1.096),(-.045,3.517,2.629),.027)
        for y,z in ((1.242,.286),(3.363,1.665)):
            p('rail',-.064,-.027,y,y+.031,z,1.096+(y-1.214)*.666+.026)
        p('light',-.226,.226,2.314,2.784,3.392,3.42)

    def floor(self, side, width):
        # Stop the shop floor at the two splayed jambs so the original
        # mosaic extends over the full trapezoidal porch.
        corners = ((.959,.043), (1.927,-1.212), (width,-1.212),
                   (width,4.03), (.959,4.03))
        self.prism('oak','oak',[self.point(side*x,y,0).xy for x,y in corners],.031,.05)

    def centre(self):
        p = self.panel
        self.floor(-1,7.36)
        p('mint',-7.346,-7.256,-1.221,4.14,.075,3.577)
        p('lining',-7.34,-1.02,4.054,4.15,.075,3.577)
        p('cove',-7.28,-1.018,4.003,4.069,3.014,3.361)
        p('cove',-7.254,-7.17,-1.217,4.042,3.014,3.361)
        # A perch along both bays, three orange seats, and the curved desk.
        p('oak',-7.197,-2.282,-1.222,-.835,.992,1.065)
        for x in (-6.42,-5.44,-4.02):
            self.post('rail',x,-.586,[(.081,.166),(.128,.158),(.142,.047),(.75,.047)],5)
            self.post('sienna',x,-.586,[(.736,.178),(.805,.19)],7)
        x,y=-3.452,1.382
        self.post('oak',x,y,[(.081,.882),(.912,.882)],12)
        self.post('ivory',x,y,[(.893,.94),(.966,.94)],12)
        p('rail',x-.325,x+.325,y-.019,y+.084,1.107,1.482)
        p('rail',x-.064,x+.061,y,y+.047,.965,1.23)
        p('displays',-6.716,-5.018,3.976,4.026,1.166,2.486)
        p('displays',-7.164,-7.033,.041,2.941,.976,2.385)
        for z in (.933,1.284,1.634,1.977):
            p('oak',-7.25,-6.97,.041,2.941,z,z+.045)
        p('oak',-2.05,-1.864,.172,1.727,.762,.808)
        for y in (.411,1.24):
            self.post('rail',-2.214,y,[(.081,.132),(.62,.082)],5)
            self.post('sienna',-2.214,y,[(.613,.155),(.679,.155)],6)
        p('cove',-5.886,-3.729,3.157,3.746,.076,.491)
        p('mint',-5.886,-3.729,3.682,3.827,.491,1.17)
        for x in (-6.34,-3.701):
            p('light',x-.085,x+.085,-.524,2.909,3.412,3.448)

    def shirt(self, x, tint):
        # Cut the shoulder, sleeve, waist and neck from one thin solid.
        half = [(.232,1.235),(.216,1.711),(.292,1.634),(.388,1.733),
                (.269,1.863),(.099,1.933),(.057,1.876)]
        edge = [(x+u,z) for u,z in half] + [(x-u,z) for u,z in reversed(half)]
        n = len(edge)
        vertices = [self.point(a,y,z) for y in (-.943,-.849) for a,z in edge]
        faces = [tuple(range(n)),tuple(reversed(range(n,2*n)))]
        for i in range(n):
            j = (i+1)%n
            faces.append((i,i+n,j+n,j))
        self.add(tint,tint,vertices,faces)
        patch = 'scarlet' if tint=='ivory' else 'ivory'
        self.panel(patch,x-.106,x+.106,-.951,-.94,1.663,1.735)

    def shop(self):
        p = self.panel
        self.floor(1,7.327)
        p('lining',.975,7.332,3.793,3.874,.057,3.538)
        p('lining',7.249,7.332,-1.21,3.873,.057,3.538)
        p('ivory',2.306,7.16,-1.224,-.521,.074,1.028)
        # Garment silhouettes and folded displays are estimates, kept clear
        # of the transoms and the existing three basement lights.
        for j,x in enumerate((2.922,4.683,6.276)):
            p('rail',x-.019,x+.019,-.918,-.873,1.025,2.032)
            p('light',x-.419,x+.419,-.937,-.747,3.423,3.481)
            tint = ('scarlet','ivory','navy')[j]
            self.shirt(x,tint)
        p('displays',1.781,7.124,3.429,3.762,.851,2.546)
        for z in (.801,1.211,1.638,2.061,2.526):
            p('ivory',1.766,7.145,3.338,3.795,z,z+.05)
        for x in (3.541,5.312):
            p('ivory',x-.025,x+.025,3.351,3.765,.111,2.531)

    def build(self):
        self.portal()
        self.painted('displays',shop_displays(),'Volunteer notices, pamphlets and folded clothing')
        self.glass_finish('shop_glass',.221)
        self.glass_finish('door_glass',.254)
        self.glass_finish('transom',.458)
        windows = self.replace_finish(0,'street_windows','shop_glass')
        # Preserve the glazing and material indices upstairs.
        mesh = windows.data
        src = bpy.data.objects[self.archive[0]].data
        for mat in src.materials:
            mesh.materials.append(mat)
        for face in mesh.polygons:
            if face.center.z>3.5:
                face.material_index = 1+src.polygons[face.index].material_index
        lights = self.replace_finish(1,'fanlights','transom')
        lights.visible_shadow = False
        for key,rgb in {'oak':(.549,.32,.153),'panel':(.157,.033,.017),'mahogany':(.273,.066,.035),
                        'lining':(.752,.744,.693),'cove':(.093,.274,.241),'tile':(.417,.398,.352),
                        'landing':(.136,.144,.138),'mint':(.376,.527,.393),'sienna':(.754,.181,.059),
                        'tread':(.348,.338,.321),'rail':(.047,.049,.052),'scarlet':(.539,.024,.033),
                        'ivory':(.811,.783,.728),'navy':(.057,.079,.118)}.items():
            self.finish_material(key,rgb)
        self.finish_material('brass',(.482,.355,.177),.36,.51)
        self.finish_material('light',(1.,.934,.783),light=2.1)
        self.joinery()
        self.stairs()
        self.centre()
        self.shop()
        self.panel('lining',-7.34,7.34,-1.19,4.122,3.496,3.526)
        parts = self.finish()
        mesh = bpy.data.objects[self.prefix+'displays'].data
        for face in mesh.polygons:
            board,orientation = divmod(face.index,6)
            left,right = ((144,246),(4,137),(253,380))[board]
            if orientation == (5 if board==1 else 2):
                self.uv_box(mesh,face,left/384,right/384,.016,.984,1)
            else:
                self.uv_box(mesh,face,0,.003,0,.003)
        bpy.data.objects[self.prefix+'door_glass'].visible_shadow = False
        return [windows,lights,*parts]

    def verify_fit(self):
        self.portal()
        src = bpy.data.objects[self.archive[0]].data
        mesh = bpy.data.objects[self.prefix+'street_windows'].data
        lower=0
        for poly in mesh.polygons:
            if poly.center.z>3.5:
                assert mesh.materials[poly.material_index]==src.materials[src.polygons[poly.index].material_index]
            else:
                assert poly.material_index==0
                lower+=1
        assert lower==12
        for x in (-5.051,3.035):
            assert abs(self.distance('street_windows',x,-2,1.69,self.v)-.735)<.001
        for i in range(9):
            length=self.distance('tread',-.58,1.324+i*.26,2.087,-UP)
            assert abs(length-(2.087-.115-(i+1)*.173))<.001
        assert abs(self.distance('door_glass',-.314,-.39,1.69,self.v)-.411)<.001
        assert abs(self.distance('ivory',-3.452,1.382,2,-UP)-1.034)<.001
        return dict(retainedTriangles=self.retained(('street_windows','fanlights')),
                    map=self.check_image('displays',shop_displays()),activeDoorM=.99,upperRisers=9,verifiedGroundFaces=lower,
                    retainedUpperFaces=len(mesh.polygons)-lower,volunteerCentreStools=3)


BASE = ROOT/'result/blender'
PREVIOUS = BASE/'v366-verified'
OUTPUT = BASE/'v367-verified'
EDITION = EntranceEdition(
    367, PREVIOUS/'LSE_campus_detailed_v366.blend',
    'da82c3ad9821dad65f0ab969bababa8c84ea90ca3f0f789143bca6436aa697f3',
    PREVIOUS/'stage366', OUTPUT/'LSE_campus_detailed_v367.blend', OUTPUT/'stage367',
    'George IV street corner, Portugal Street paving, Lincoln Chambers foyer and shop windows',
    (George,Chambers),
)


def verify(edition=EDITION):
    images = {'GIV367_gantry.png':display_panels(),'LCH367_displays.png':shop_displays()}
    check_edition(edition,expected_images=[
        dict(name=name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        for name,raw in images.items()
    ])


if __name__ == '__main__':
    build(EDITION)

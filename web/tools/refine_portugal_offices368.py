"""Portugal Street, Nos. 6 and 7. Work in metres on the registered wall planes."""
from collections import Counter
import hashlib
from math import atan2, cos, pi, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web/tools'))
from integrate_campus284 import read
from refine_campus_entrances363 import EntranceEdition, UP, build, verify as verify_edition
from refine_cow_exterior255 import components, face_records
from refine_portsmouth_corner367 import StreetRoom
from refine_portsmouth_shops366 import Canvas

BASE = ROOT/'result/blender'
RINGS = {b['code']: b['rings'][0] for b in read(BASE/'site_geometry.json')['buildings']
         if b['code'] in ('COW','LAK')}
GUIDE = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/cowdray-house'
CORNER = 'https://commons.wikimedia.org/wiki/File:6_and_7_Portugal_Street_and_5_St_Clement%27s_Lane%2C_December_2022_01.jpg'
ESTATE = 'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate'


def catalogue(name):
    sources = read(ROOT/f'data/collections/{name}/sources.json')['references']
    return {row['path']:row['url'] for row in sources if row.get('path')}


# Low-resolution painted enamel lettering stays legible at approach distance.
# Both viewing modes use these packed, original graphics.
GLYPHS = dict(zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ', (
    '699f999','e99e99e','7888887','e99999e','f88e88f','f88e888','788b997',
    '999f999','7222227','3111196','99ace99','888888f','9ff9999','9ddbb99',
    '6999996','e99e888','69999b7','e99ea99','788611e','7222222','9999996',
    '9999966','9999ff9','9966699','9996222','f11248f')))


def lettering(panel, line, x, y, sx, sy, ink):
    for c in line:
        if c in GLYPHS:
            for j,row in enumerate(GLYPHS[c]):
                for i in range(4):
                    if int(row,16) & (8>>i):
                        panel.rect(x+i*sx, y+(6-j)*sy,sx,sy,ink)
        x += (4 if c == " " else 5)*sx


def painted_details(code):
    # One atlas per property, also used by the Blender renders.
    canvas = Canvas(512,256,'263031')
    p = canvas.rect
    for row in range(2):
        y = 131+row*63
        for i in range(32):
            x = i*16
            p(x,y,16,61,'838785' if row else 'a5aaa0')
            p(x+1,y,13,61,'e3dfcc' if row else 'c5cbbe')
            p(x+2,y,2,61,'f2ebdb' if row else 'd7dccc')
            p(x+12,y,2,61,'b7b8a8')
        p(0,y+57,512,4,'71766e',.5)
    if code == 'COW':
        p(1,1,226,52,'f2eee2')
        lettering(canvas,'PORTUGAL',14,29,3,3,'192b3b')
        lettering(canvas,'STREET  WC',14,7,3,3,'192b3b')
        p(231,1,72,117,'123478')
        p(262,15,11,76,'fffdfa')
        for i in range(32):
            p(240+i//2,68+i,13,1,'fffdfa')
            p(281-i//2,68+i,13,1,'fffdfa')
        p(267,80,1,25,'fffdfa')
        p(310,2,133,117,'212d3c')
        p(318,78,32,32,'c5251d')
        lettering(canvas,'LSE',320,85,2,2,'fffefe')
        lettering(canvas,'COWDRAY',318,47,3,3,'f5f6ff')
        lettering(canvas,'HOUSE',318,21,3,3,'f5f6ff')
        p(448,1,62,122,'495155')
        p(452,76,53,39,'1d2427')
        for i in range(3):
            for j in range(4):
                p(455+i*17,10+j*15,11,10,'b9bdaa')
        # Dark transfer grille below the office bow.
        for i in range(14):
            p(6+i*16,58,3,69,'4b5150')
        for y in (60,92,121):
            p(2,y,220,2,'626663')
    else:
        # Door plate, small information card and the separate road sign.
        p(3,3,114,114,'202c38')
        p(10,83,28,28,'bd261e')
        lettering(canvas,'LSE',13,90,1,2,'fffefe')
        lettering(canvas,'LAKATOS',9,56,3,3,'fffff4')
        lettering(canvas,'BUILDING',17,30,2,3,'e9eee4')
        p(135,7,102,94,'ebe8df')
        p(142,72,89,21,'647981')
        for n in range(5):
            p(144,15+n*11,64+n*3,3,'3e4b58')
        p(254,54,253,71,'f2f0e6')
        lettering(canvas,'GIVE',264,61,6,8,'202028')
        lettering(canvas,'WAY',403,61,7,8,'202028')
    return canvas.png()


class OfficeFront(StreetRoom):
    """Positive depth points into the room. The polygon winds clockwise."""
    def wall(self, code, edge, centered=False):
        a,b = (Vector((*q,0)) for q in RINGS[code][edge:edge+2])
        self.u = (b-a).normalized()
        self.v = self.u.cross(UP)
        self.angle = atan2(self.u.y,self.u.x)
        self.origin = (a+b)/2 if centered else a
        self.length = (b-a).length

    def finishes(self):
        self.painted('print',painted_details(self.code),'Curtains, door and street plates')
        self.areas = []
        for key,values in {
            'plaster':(.786,.735,.635), 'oak':(.273,.142,.081),
            'iron':(.027,.033,.044), 'metal':(.235,.251,.245),
            'frame':(.811,.794,.702), 'stone':(.616,.559,.436),
            'night':(.043,.053,.062),'felt':(.087,.128,.143),
            'teal':(.263,.38,.378),'red':(.55,.034,.019)}.items():
            self.finish_material(key,values)
        self.finish_material('light',(1.,.847,.534),light=2.18)
        self.glass_finish('glass',.21)

    def print(self, left, right, depth, bottom, top, area, thickness=.012):
        self.panel('print',left,right,depth,depth+thickness,bottom,top)
        self.areas.append(area)

    def finish_panels(self):
        parts = self.finish()
        mesh = bpy.data.objects[self.prefix+'print'].data
        assert len(mesh.polygons)==6*len(self.areas)
        for face in mesh.polygons:
            i,side = divmod(face.index,6)
            x,y,w,h = self.areas[i]
            if side == 3:
                self.uv_box(mesh,face,x/512,(x+w)/512,y/256,(y+h)/256,2)
            else:
                self.uv_box(mesh,face,.0001,.001,.001,.002)
        for obj in parts:
            if obj.data.materials[0].get('webClosedGlazing'):
                obj.visible_shadow=False
        return parts

    def plate(self, key, edge, front, back):
        # Closed profile facing the pavement. Clockwise x-z order gives an
        # outward normal in this left-handed facade frame.
        n=len(edge)
        if sum(x*v-u*z for (x,z),(u,v) in zip(edge,edge[1:]+edge[:1]))>0:
            edge = list(reversed(edge))
        vs = [self.point(x,d,z) for d in (front,back) for x,z in edge]
        fs = [tuple(range(n)),tuple(reversed(range(n,2*n)))]
        for i in range(n):
            j=(i+1)%n
            fs.append((i,i+n,j+n,j))
        self.add(key,key,vs,fs)

    def room(self, left, right, depth, floor):
        p=self.panel
        p('oak',left,right,.26,depth,floor-.046,floor)
        p('plaster',left,right,depth,depth+.06,floor,4.02)
        for x in (left,right-.08):
            p('plaster',x,x+.08,.322,depth,floor,4.02)
        p('plaster',left,right,.28,depth,3.972,4.033)
        for n in (.24,.76):
            x=left+(right-left)*n
            p('light',x-.63,x+.63,1.35,1.54,3.94,3.975)
        # A shallow office study visible above the privacy band.
        mid=(left+right)/2
        p('oak',mid-1.12,mid+1.12,1.49,2.19,floor+.71,floor+.773)
        for x in (mid-.98,mid+.94):
            p('iron',x,x+.043,1.61,2.126,floor,floor+.71)
        p('iron',mid-.314,mid+.267,1.758,1.85,floor+.911,floor+1.31)
        p('metal',mid-.058,mid+.058,1.77,1.82,floor+.766,floor+.94)
        p('felt',mid+.45,mid+1.06,2.452,2.552,floor+.445,floor+1.12)
        p('oak',mid+.46,mid+1.036,2.175,2.5,floor,floor+.464)

    def slim_rod(self, key, start, end, radius):
        """A light tubular frame at street scale."""
        a,b = self.point(*start),self.point(*end)
        axis = (b-a).normalized()
        u = axis.orthogonal().normalized()
        v = axis.cross(u)
        points = [p+radius*(u*cos(q)+v*sin(q)) for p in (a,b) for q in (0,tau/3,2*tau/3)]
        self.add(key,key,points,[(2,1,0),(3,4,5),(0,1,4,3),(1,2,5,4),(2,0,3,5)])

    def stand(self, x, y, z):
        arc=[(-.42,.0),(-.42,.748),(-.342,.823),(.342,.823),(.42,.748),(.42,.0),
             (.37,.0),(.37,.721),(.316,.773),(-.316,.773),(-.37,.721),(-.37,.0)]
        self.plate('iron',[(x+a,z+b) for a,b in arc],y-.024,y+.024)

    def bicycle(self, x, y, z, tint, basket=False):
        def rod(key,a,b,r):
            self.slim_rod(key,(x+a[0],y,z+a[1]),(x+b[0],y,z+b[1]),r)
        n=14
        for hx in (x-.534,x+.534):
            points,faces=[],[]
            for i in range(n):
                angle=(i+.5)*tau/n
                for r,d in ((.34,0),(.308,-.024),(.308,.024)):
                    points.append(self.point(hx+r*cos(angle),y+d,z+.34+r*sin(angle)))
                for j in range(3):
                    a,b=3*i+j,3*i+(j+1)%3
                    faces.append((a,b,(b+3)%(3*n),(a+3)%(3*n)))
            if self.u.cross(self.v).z>0:
                faces=[f[::-1] for f in faces]
            self.add('iron','iron',points,faces)
            for a in (.59,2.161):
                dx,dz=.313*cos(a),.313*sin(a)
                self.slim_rod('metal',(hx-dx,y,z+.34-dz),(hx+dx,y,z+.34+dz),.007)
        hub=(-.534,.34)
        crank=(-.084,.312)
        head=(.401,.788)
        seat=(-.204,.822)
        for a,b in ((hub,crank),(hub,seat),(crank,seat),(crank,head),
                    (seat,head),((.534,.34),head),(head,(.379,1.044))):
            rod(tint,a,b,.024)
        self.slim_rod('metal',(x+.379,y-.218,z+1.025),(x+.379,y+.218,z+1.025),.024)
        self.panel('night',x-.329,x-.094,y-.073,y+.073,z+.810,z+.872)
        if basket:
            for level in (.741,.816,.891,.966):
                self.panel('oak',x+.44,x+.804,y-.168,y+.168,z+level,z+level+.056)
            for a in (.47,.752):
                self.panel('iron',x+a,x+a+.019,y-.174,y+.173,z+.72,z+1.012)
            rod('metal',(.4,.753),(.81,.731),.027)

class Cowdray(OfficeFront):
    code='COW'
    # The short window between the corner door and the bow has a brick
    # surround. Keep the full bow and the far return, including their UVs.
    partial=('stone_end_pilasters','pilaster_caps_and_feet','modillions',
             'curved_stone_plinths','stone_sills','bowed_window_glazing',
             'glazing_rails','glazing_mullions')
    archive=('COW299_eighteen_door_lights','COW299_fanlight_glass',
             'COW299_sign_mounting_rail','COW299_red_lse_sign_square',
             'COW299_lse_vector_letters','COW299_cowdray_house_letters',
             'COW333_recessed_room_shadow','COW333_moulded_entablature',
             *('COW333_'+key for key in partial))
    evidence={**catalogue('cowdray333'),
              'data/collections/cowdray-exterior299/cowdray-corner-2022.jpg':CORNER,
              'data/建筑图片/COW_Cowdray House/01_建筑实拍/campus_photos_round2_COW_cow_russell_05.jpg':
                'https://www.russellcawberry.com/projects/cowdray-house'}
    references=(GUIDE,'https://historicengland.org.uk/listing/the-list/list-entry/1263524')
    limits=('The active leaf, three steps and second opening use AccessAble. Photographs constrain the '
            'arch, grille, cycle stands, plaques and kerb. Office furniture, pavement widths, '
            'the inner lobby depth and street furniture positions are estimates.')

    def retained_region(self, obj):
        self.wall('COW',5)
        keep=set()
        for island in components(obj):
            xs=[self.u.dot(obj.matrix_world@obj.data.vertices[i].co-self.origin) for i in island]
            if min(xs)>2.45:
                keep.update(island)
        assert keep and len(keep)<len(obj.data.vertices), obj.name
        return keep

    def split(self, family):
        old=bpy.data.objects['COW333_'+family]
        keep=self.retained_region(old)
        new=old.copy()
        new.data=old.data.copy()
        new.name=new.data.name=self.prefix+family
        edit=bmesh.new()
        edit.from_mesh(new.data)
        edit.verts.ensure_lookup_table()
        bmesh.ops.delete(edit,geom=[v for v in edit.verts if v.index not in keep],context='VERTS')
        edit.to_mesh(new.data)
        edit.free()
        self.collection.objects.link(new)
        return new

    def check_region(self):
        count=0
        for family in self.partial:
            old=bpy.data.objects['COW333_'+family]
            kept=bpy.data.objects[self.prefix+family]
            keep=self.retained_region(old)
            assert old.hide_render and not kept.hide_render
            assert old.matrix_world==kept.matrix_world
            assert old.data.materials[0]==kept.data.materials[0]
            expected=Counter(r for f,r in zip(old.data.polygons,face_records(old))
                             if all(i in keep for i in f.vertices))
            assert Counter(face_records(kept))==expected,family
            count+=len(kept.data.loop_triangles)
        return count

    def brick_return(self):
        self.wall('COW',5)
        p=self.panel
        # Match the first upper bay and keep the arched side light recessed.
        x,r,spring=1.272,.557,3.212
        self.finish_material('brick',(.342,.128,.067))
        for a,b in ((0,x-r),(x+r,2.442)):
            p('brick',a,b,-.033,.314,.018,4.9)
        p('brick',x-r,x+r,-.033,.314,.018,.716)
        for i in range(6):
            p('stone',-.002,.275,-.044,-.022,.276+i*.775,.486+i*.775)
        def arc(radius):
            return [(x-radius*cos(i*pi/12),spring+radius*sin(i*pi/12)) for i in range(13)]
        self.plate('brick',arc(r)+[(x+r,4.9),(x-r,4.9)],-.033,.314)
        self.plate('frame',arc(r)+list(reversed(arc(r-.067))),-.065,.13)
        self.plate('glass',[(x-r,.782)]+arc(r)+[(x+r,.782)],.101,.121)
        for a in (x-r,x+r-.062):
            p('frame',a,a+.062,-.024,.133,.782,spring)
        for a in (x-.176,x+.176):
            p('frame',a-.016,a+.016,.031,.11,.797,spring+.439)
        for z in (.807,1.29,1.769,2.248,2.731,spring):
            h=.043 if z in (.807,1.769,spring) else .019
            p('frame',x-r,x+r,.012,.099,z-h,z+h)
        p('stone',x-.673,x+.673,-.236,.267,.696,.788)
        self.print(x-r,x+r,.287,.799,3.784,(5,134,299,54))
        p('stone',2.442,2.861,-.131,.349,.028,4.9)
        for z in (.117,3.79,3.963):
            p('stone',2.387,2.882,-.221,.147,z,z+.119)
        for lo,hi,depth in ((3.99,4.29,.105),(4.29,4.40,.18),(4.40,4.67,.085),
                            (4.67,4.765,.211),(4.765,4.805,.175),(4.805,4.9,.045)):
            p('stone',2.861,self.length,-depth,.35,lo,hi)
        p('iron',2.229,2.325,-.15,.004,.106,4.906)
        # The lower part of the glazed bow has a dark grille. Above it
        # the glazing is clear, with blinds drawn only at the sides.
        self.room(2.94,12.576,3.96,.495)
        self.print(3.132,10.235,.187,.526,1.601,(5,60,215,64))
        self.print(3.143,4.604,.401,1.605,3.992,(3,196,159,54))
        self.print(8.796,10.242,.401,1.605,3.992,(4,196,153,54))
        self.print(10.489,12.536,.298,.539,3.974,(3,133,277,56))
        p('metal',6.347,6.968,-.495,-.178,4.398,4.521)
        p('light',6.404,6.91,-.477,-.292,4.366,4.398)
        p('metal',6.582,6.726,-.321,-.082,4.414,4.631)

    def entrance(self):
        self.wall('COW',4,True)
        p=self.panel
        # The primary door is retained. A second, nominal 1.40 m pair
        # stands inside the vestibule behind its eighteen upper lights.
        p('stone',-1.031,1.031,.0,2.574,.367,.449)
        for x in (-1.065,.968):
            p('plaster',x,x+.097,.415,2.597,.449,3.84)
        p('plaster',-1.065,1.065,.425,2.6,3.77,3.873)
        p('plaster',-1.06,1.06,2.576,2.65,.447,3.79)
        p('glass',-.69,.69,1.916,1.941,.534,2.671)
        for a in (-.77,0,.77):
            p('oak',a-.035,a+.035,1.851,1.96,.45,2.804)
        for z in (.458,2.676):
            p('oak',-.8,.8,1.854,1.96,z,z+.122)
        for sign in (-1,1):
            a=sign*.89
            p('plaster',a-.12,a+.12,1.927,2.039,.458,2.802)
        p('plaster',-.966,.966,1.939,2.011,2.805,3.762)
        p('light',-.291,.291,.512,1.034,3.611,3.694)
        p('light',-.233,.233,.245,.323,2.994,3.036)
        # The handbook shows two letter plates and the sign on the jamb.
        for a in (-.372,.372):
            p('metal',a-.16,a+.16,-.065,-.016,1.446,1.503)
        p('metal',-1.363,-.877,-.55,-.4,1.825,2.277)
        self.print(-1.348,-.893,-.569,1.846,2.254,(312,4,128,113))
        # The reader sits on the same jamb as the identifying plaque.
        p('metal',-1.28,-.96,-.527,-.414,1.098,1.687)
        self.print(-1.255,-.985,-.543,1.104,1.672,(450,4,56,115))
        self.wall('COW',3)
        a=self.length-1.62
        self.print(a-.59,a+.59,-.172,3.701,3.989,(2,2,225,50))

    def pavement(self):
        # All four courses use the same rounded kerb path along the lane,
        # entrance and frontage. No floating gaps around the masonry steps.
        a,b,c,d=[Vector(q) for q in RINGS['COW'][3:7]]
        def normal(x,y):
            t=(y-x).normalized()
            return Vector((-t.y,t.x))
        n,m,k=normal(a,b),normal(b,c),normal(c,d)
        def course(gap):
            path=[a+n*(1.1+gap)]
            for point,left,right,w,h in ((b,n,m,1.208,2.53),(c,m,k,2.53,2.063)):
                for j in range(3):
                    f=j/2
                    path.append(point+left.lerp(right,f).normalized()*(w*(1-f)+h*f+gap))
            return path+[d+k*(2.038+gap)]
        self.prism('pavement','pavement',[a,b,c,d]+course(-.138)[::-1],-.061,.10)
        for key,x,w,bottom,top in (('kerb',-.138,.138,-.06,.043),
                                   ('paint',.067,.048,.023,.031),
                                   ('paint',.182,.048,.023,.031)):
            self.prism(key,key,course(x)+course(x+w)[::-1],bottom,top-bottom)
        self.wall('COW',5)
        self.post('iron',.33,-1.714,[(.039,.075),(.258,.061),(3.286,.051)],6)
        self.panel('iron',.092,.567,-1.796,-1.668,2.003,2.737)
        self.print(.105,.554,-1.81,2.018,2.722,(233,2,68,113))
        self.stand(10.946,-1.671,.039)
        self.bicycle(10.932,-1.786,.039,'teal')
        self.wall('COW',3)
        x=self.length-1.118
        self.post('iron',x,-.623,[(.039,.183),(.912,.183),(.994,.204)],7)
        self.panel('metal',x-.161,x+.161,-.828,-.687,.733,.888)

    def build(self):
        self.finishes()
        self.glass_finish('fan',.313)['webClosedGlazing']=False
        doors=self.replace_finish(0,'lights','glass')
        fan=self.replace_finish(1,'fanlight','fan')
        doors.visible_shadow=fan.visible_shadow=False
        kept=[self.split(family) for family in self.partial]
        self.finish_material('kerb',(.345,.314,.266))
        self.finish_material('pavement',(.397,.376,.338))
        self.finish_material('paint',(.742,.553,.149))
        self.brick_return()
        self.entrance()
        self.pavement()
        return [doors,fan,*kept,*self.finish_panels()]

    def verify_fit(self):
        retained=self.retained(('lights','fanlight'))+self.check_region()
        self.wall('COW',4,True)
        for i,d in enumerate((.56,.75,1.05)):
            assert abs(self.distance_to_steps(d)-(.55+.15*i))<.001
        assert abs(self.distance('glass',.26,.7,1.492,self.v)-1.216)<.001
        assert abs(self.distance('pavement',0,-1.85,1,-UP)-.961)<.001
        self.wall('COW',5)
        assert abs(self.distance('glass',1.37,-.34,2.025,self.v)-.441)<.001
        assert abs(self.distance('print',6.28,.06,1.238,self.v)-.127)<.001
        for x in (1.1,3.88,9.,12.7):
            assert abs(self.distance('pavement',x,-.756,1,-UP)-.961)<.001
        return dict(retainedTriangles=retained,outerOpeningM=.73,innerOpeningM=1.40,
                    originalSteps=3,archLights=1,retainedBow=True,
                    map=self.check_image('print',painted_details(self.code)))

    def distance_to_steps(self, d):
        from mathutils.bvhtree import BVHTree
        stone=bpy.data.objects['COW217_COW_D5_portal118_stone']
        tree=BVHTree.FromObject(stone,bpy.context.evaluated_depsgraph_get())
        return tree.ray_cast(self.point(0,-d,1),-UP,2)[3]


class Lakatos(OfficeFront):
    code='LAK'
    archive=('LAK334_recessed_window_backdrop','LAK334_setback_entrance_interior',
             'LAK334_plaza_pediment_scrolls')
    evidence={**catalogue('lakatos334'),
              'data/建筑图片/LAK_Lakatos Building/01_建筑实拍/exteriors_lse_estate_010.jpg':ESTATE}
    references=('https://historicengland.org.uk/listing/the-list/list-entry/1263524',)
    limits=('The current property guide is a publication reference. Its capture date is unknown. '
            'Glazing privacy finish, blinds, desk, joinery depths, crest ornament and bicycle '
            'positions are approximate. The visible workspace is not a full ground-floor plan.')

    def office(self):
        self.wall('LAK',0)
        p=self.panel
        self.room(.642,7.751,4.014,.074)
        # Pale lower screen and curtains, on the room side of the bowed
        # glass. Leave the open band and the outer pair of doors clear.
        p('teal',2.211,6.17,.093,.128,.241,1.059)
        self.print(2.206,3.278,.247,1.055,3.917,(2,131,173,57))
        self.print(5.104,6.18,.247,1.055,3.917,(2,131,173,57))
        self.print(3.267,5.115,.364,2.853,3.912,(3,196,252,55))
        p('metal',2.202,6.18,.239,.426,3.886,3.966)
        for x in (1.393,6.973):
            p('plaster',x-.661,x+.661,2.184,2.278,.077,3.948)
            p('felt',x-.521,x+.521,.709,1.617,.073,.085)
            p('teal',x-.473,x+.473,2.139,2.198,.153,2.59)
            p('plaster',x-.407,x+.406,2.125,2.148,1.186,2.489)
            p('oak',x-.044,x+.044,2.092,2.138,1.158,2.498)
            p('iron',x-.382,x-.347,2.093,2.151,.917,1.15)
        # Keep the fascia bare. The plate and reader occupy the free
        # strip between the right stone return and the rainwater pipe.
        p('stone',.454,7.931,-.21,-.124,4.101,4.421)
        p('iron',.045,.317,-.265,-.128,1.478,1.906)
        self.print(.058,.304,-.278,1.643,1.893,(4,5,112,112))
        self.print(.059,.303,-.278,1.493,1.637,(139,9,95,89))
        p('metal',.086,.279,-.251,-.125,1.042,1.424)
        for z in (1.17,1.281):
            p('night',.109,.257,-.265,-.248,z,z+.036)
        p('iron',4.082,4.344,-.496,-.12,4.462,4.595)
        p('light',4.119,4.308,-.451,-.29,4.424,4.474)

    def crest(self):
        # Model the relief as a shield, stepped border and two leaf sprays.
        # The small heraldic charges are silhouettes from the oblique view.
        self.wall('LAK',1,True)
        def shield(key,r,depth):
            edge=[(-.95,.54),(-.54,.646),(0,.728),(.54,.646),(.95,.54),
                  (.879,-.113),(.526,-.515),(0,-.726),(-.526,-.515),(-.879,-.113)]
            self.plate(key,[(x*r,z+16.977)for x,z in edge],depth,depth+.071)
        shield('stone',.581,-.449)
        shield('shield',.485,-.503)
        for row,n in enumerate((1,4,3)):
            for i in range(n):
                x,z=(i-(n-1)/2)*.185,17.377-row*.315
                self.plate('metal',[(x-.053,z+.061),(x+.053,z+.061),(x+.038,z-.064),
                                    (x,z-.103),(x-.038,z-.064)],-.531,-.494)
        for sign in (-1,1):
            for i in range(6):
                x=.527+i*.285
                z=16.851-.158*i
                for side in (-1,1):
                    edge=[(x,z),(x+.164,z+side*.148),(x+.411,z+.124*side),
                          (x+.208,z-.103)]
                    self.plate('stone',[(sign*u,h)for u,h in edge],-.428+i*.004,-.293)
            for x,z in ((.52,17.118),(.497,17.425),(.253,17.71)):
                self.plate('stone',[(sign*(x+.163*cos(t*tau/5)),z+.17*sin(t*tau/5))
                                   for t in range(5)],-.435,-.312)
        self.plate('frame',[(-.164,16.368),(-.104,16.02),(.104,16.02),(.164,16.368)],-.502,-.306)

    def street(self):
        self.wall('LAK',0)
        self.stand(3.185,-1.832,.046)
        self.stand(5.258,-1.832,.046)
        self.bicycle(3.166,-1.981,.05,'red',True)
        self.post('iron',7.881,-2.149,[(.041,.067),(.528,.066),(2.866,.041)],6)
        def triangle(key,w,front):
            self.plate(key,[(7.881-w,2.522+w*.54),(7.881+w,2.522+w*.54),
                            (7.881,2.522-w*1.125)],front,front+.022)
        triangle('red',.506,-2.226)
        triangle('frame',.391,-2.242)
        self.print(7.685,8.077,-2.249,2.559,2.686,(256,55,130,68),.008)
        self.print(7.759,8.003,-2.249,2.448,2.555,(395,55,110,68),.008)
        self.wall('LAK',1)
        x=3.842
        self.post('iron',x,-1.663,[(.04,.14),(.164,.145),(.73,.098),(.817,.119),
                    (.9,.069),(3.434,.051),(3.575,.16)],6)
        self.post('light',x,-1.663,[(3.57,.135),(4.003,.224)],6)
        self.post('iron',x,-1.663,[(3.991,.257),(4.06,.238),(4.199,.041)],6)
        for i in range(4):
            dx,dy=cos(pi*i/2),sin(pi*i/2)
            self.slim_rod('iron',(x+.14*dx,-1.663+.14*dy,3.561),
                          (x+.22*dx,-1.663+.22*dy,4.024),.019)

    def build(self):
        self.finishes()
        self.finish_material('shield',(.455,.583,.629))
        self.office()
        self.crest()
        self.street()
        return self.finish_panels()

    def verify_fit(self):
        self.wall('LAK',0)
        assert abs(self.distance('teal',4.12,-.45,.793,self.v)-.543)<.001
        assert abs(self.distance('print',2.815,-.4,2.106,self.v)-.647)<.001
        assert abs(self.distance('print',.182,-1.,1.738,self.v)-.722)<.001
        assert abs(self.distance('oak',4.21,1.692,2,-UP)-1.153)<.001
        self.wall('LAK',1,True)
        assert abs(self.distance('shield',.013,-.843,16.91,self.v)-.34)<.001
        return dict(flankingDoorPairs=2,cycleStands=2,shieldCharges=8,
                    map=self.check_image('print',painted_details(self.code)))


PREVIOUS=BASE/'v367-verified'
OUTPUT=BASE/'v368-verified'
EDITION=EntranceEdition(
    368, PREVIOUS/'LSE_campus_detailed_v367.blend',
    '5f12e8a191642762861ca670ef4ac7b9a8be40353ba0d7b3074c32e72c71acce',
    PREVIOUS/'stage367', OUTPUT/'LSE_campus_detailed_v368.blend', OUTPUT/'stage368',
    'Nos. 6 and 7 Portugal Street, corner arch, office glazing, street surface and cycle stands',
    (Cowdray,Lakatos),
)


def verify():
    images=[]
    for cls in EDITION.fronts:
        raw=painted_details(cls.code)
        images.append(dict(name=cls.code+'368_print.png',bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    verify_edition(EDITION,expected_images=images)


if __name__=='__main__':
    build(EDITION)

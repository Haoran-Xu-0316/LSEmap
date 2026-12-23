"""Two retail frontages on Portsmouth Street, in the campus coordinate system.

The shop floor visible from the street is an estimate. It does not move, scale
or replace either independent interior study. Distances are metres.
"""
import hashlib
import random
import struct
import sys
import tempfile
import zlib
from math import atan2, cos, sin, tau
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'web/tools'))
from build_por_bookshop301 import SOURCES as BOOKS, SOURCE_DIR
from integrate_campus284 import read
from refine_campus_entrances363 import EntranceEdition, UP, build, verify as verify_entrances
from refine_kingsway_entrances364 import GlazedFrontage
from refine_portsmouth_facade300 import SOURCES as CORNER


def book_finish():
    """Six rows of tightly spaced spines above two rows of face-out covers."""
    atlas = Canvas(512, 256, '544638')
    rng = random.Random(366)
    inks = '964131 d9b361 373a33 285764 72a094 efe2c4 2c384b 863a4a 797048 bc754d 526988'.split()
    for row in range(8):
        x = 0
        y = row * 32
        while x < atlas.width:
            w = rng.choice((4,5,5,6,8,10)) if row < 6 else rng.choice((17,19,21))
            h = rng.randint(24,31)
            ink = rng.choice(inks)
            gold = '35312d' if ink in ('efe2c4','d9b361') else 'e3c89a'
            atlas.rect(x,y,w-1,h,ink)
            atlas.rect(x,y,1,h,'f5e0bd',.24)
            atlas.rect(x,y,w-1,2,'25190f',.3)
            atlas.rect(x+1,y+h-6,w-3,1,gold,.89)
            if row >= 6:
                atlas.rect(x+2,y+h-8,w-6,1,gold)
                atlas.rect(x+3,y+5,w-7,8,rng.choice(inks))
                atlas.rect(x+5,y+6,w-11,5,gold,.72)
            elif rng.random() < .6:
                atlas.rect(x+1,y+6,w-3,2,gold,.9)
            x += w
    return atlas.png()


def display_finish():
    """Block layout of the eight panels, without inferred or illegible wording."""
    atlas = Canvas(384,192,'32675f')
    rng = random.Random(13)
    for col in range(4):
        for row in range(2):
            x,y = col*96, row*96
            atlas.rect(x,y,96,96,'132724',.08+.025*col)
            if row and col in (0,3):
                atlas.rect(x+7,y+72,12,12,'af3130')
                for h in (73,77,81):
                    atlas.rect(x+21,y+h,27,2,'b6c4b6')
            if not row and col == 3:
                atlas.rect(x+10,y+21,30,54,'eee5ce')
                atlas.rect(x+10,y+21,12,54,'47435e')
                atlas.rect(x+14,y+24,1,46,'bb9d6f')
                continue
            if not row and col == 0:
                continue
            top = y + (57 if row else 79)
            atlas.rect(x+8,top,48+col*6,3,'efe6cf')
            for line in range(4 if col==3 else 7):
                atlas.rect(x+8,top-8-line*5,rng.randrange(45,80),2,'d6dcca',.82)
    return atlas.png()


class Canvas:
    """Small sRGB colour maps. The packed PNG is shared by Cycles and glTF."""
    def __init__(self, width, height, tone):
        self.width, self.height = width,height
        self.rows = [bytearray(bytes.fromhex(tone)*width) for _ in range(height)]

    def rect(self, x, y, width, height, tone, mix=1):
        rgb = bytes.fromhex(tone)
        for row in self.rows[y:y+height]:
            for i in range(3*x,3*min(self.width,x+width)):
                row[i] = round(row[i]*(1-mix)+rgb[i%3]*mix)

    def png(self):
        def chunk(key, value):
            return struct.pack('>I',len(value))+key+value+struct.pack('>I',zlib.crc32(key+value))
        header = struct.pack('>IIBBBBB',self.width,self.height,8,2,0,0,0)
        rows = b''.join(b'\0'+row for row in reversed(self.rows))
        return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',header)+chunk(b'sRGB',b'\0')+
                chunk(b'IDAT',zlib.compress(rows,9))+chunk(b'IEND',b''))


class Storefront(GlazedFrontage):
    center = (0,0)
    axis = (1,0)

    def edge(self, index):
        # The footprint winds clockwise. From outside, x points right, y into the shop.
        ring = next(o['rings'][0] for o in read(ROOT/'result/blender/site_geometry.json')['buildings']
                    if o['code']==self.code)
        self.origin = Vector((*ring[(index+1)%len(ring)],0))
        self.u = (Vector((*ring[index],0)) - self.origin).normalized()
        self.v = UP.cross(self.u)
        self.angle = atan2(self.u.y,self.u.x)

    def painted(self, key, raw, scope):
        self.finish_material(key,(1,1,1))
        mat = self.materials[key]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/(self.prefix+key+'.png')
            path.write_bytes(raw)
            image = bpy.data.images.load(str(path),check_existing=False)
            image.colorspace_settings.name = 'sRGB'
            image.pack()
            image.filepath = '//'+path.name
        tree = mat.node_tree
        uv = tree.nodes.new('ShaderNodeUVMap')
        uv.uv_map = 'SurfaceUV'
        tex = tree.nodes.new('ShaderNodeTexImage')
        tex.image = image
        tree.links.new(uv.outputs['UV'],tex.inputs['Vector'])
        tree.links.new(tex.outputs['Color'],tree.nodes['Principled BSDF'].inputs['Base Color'])
        mat['webBaseColorMap'] = True
        mat['webBaseColorUV'] = uv.uv_map
        mat['finishScope'] = scope

    def check_image(self, key, raw):
        mat = bpy.data.materials[self.prefix+key]
        texture = next(n for n in mat.node_tree.nodes if n.type=='TEX_IMAGE')
        assert bytes(texture.image.packed_file.data)==raw and len(raw)<20000
        return hashlib.sha256(raw).hexdigest()

    def replace_finish(self, index, name, key):
        src = bpy.data.objects[self.archive[index]]
        obj = src.copy()
        obj.data = src.data.copy()
        obj.name = obj.data.name = self.prefix+name
        self.collection.objects.link(obj)
        obj.data.materials.clear()
        obj.data.materials.append(self.materials[key])
        for f in obj.data.polygons:
            f.material_index = 0
        return obj

    def retained(self, replacements):
        triangles = 0
        for i,part in enumerate(replacements):
            src, obj = bpy.data.objects[self.archive[i]], bpy.data.objects[self.prefix+part]
            assert src.hide_render and not obj.hide_render and src.matrix_world==obj.matrix_world
            assert [v.co[:] for v in src.data.vertices]==[v.co[:] for v in obj.data.vertices]
            assert [p.vertices[:] for p in src.data.polygons]==[p.vertices[:] for p in obj.data.polygons]
            triangles += len(obj.data.loop_triangles)
        return triangles

    @staticmethod
    def uv_box(mesh, face, left, right, bottom, top, offset=0):
        uv = mesh.uv_layers.active.data
        corners = ((left,bottom),(right,bottom),(right,top),(left,top))
        for i,loop in enumerate(face.loop_indices):
            uv[loop].uv = corners[(i+offset)%4]

HANDBOOK = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
ACCESS = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/1-portsmouth-street'


class Bookshop(Storefront):
    code = 'POR'
    archive = ('POR300_retained_shop_glazing','POR300_sheffield_display_glass',
               'POR338_olive_timber_door','POR338_brushed_pull_and_anchors',
               'POR338_letter_slot_plate','POR_D5_corner_entry_back_metal',
               'POR_D5_door_kickplate_shadow','POR207_left_dark_door_pull')
    replacements = ('shop_windows','return_windows','side_door','side_pull','slot')
    evidence = {**{SOURCE_DIR+f:url for f,_,url,*_ in BOOKS},
                **{f:url for f,_,url,*_ in CORNER[-2:]},
                'data/collections/portsmouth-circulation338/street-entrance.jpg':ACCESS,
                'data/collections/portsmouth-circulation338/street-door.jpg':ACCESS}
    references = (HANDBOOK+'#page=37',
                  'https://info.lse.ac.uk/current-students/estates-division/facilities-guide/shops-banks-and-post-offices')
    limits = ('Street display follows the May 2026 photograph. Movable book carts, shelf depths, '
              'floor levels and the open leaf angle are estimates. Spines are illustrative. '
              'The street scene does not locate the separate stair or room study.')

    def fit_out(self):
        p = self.panel
        # The two shop windows see the same corner room. Its rear and side
        # cases correspond to the white fitted joinery in the host photographs.
        self.edge(1)
        loop = [(.15,.18),(4.84,.18),(6.17,1.65),(5.81,5.17),(.15,5.17)]
        footprint = [self.point(x,y,0).xy[:] for x,y in loop]
        self.prism('floor','floor',footprint,.025,.045)
        self.prism('ceiling','lining',footprint,3.445,.08)
        p('lining',.15,5.94,4.89,5.05,.07,3.46)
        p('lining',.14,.245,.25,4.9,.07,3.46)
        p('oak',.24,4.86,.19,.45,.07,.655)
        p('lining',.24,4.86,.185,.49,.655,.71)
        for start in (.29,2.69):
            p('covers',start,start+1.79,.203,.326,.712,.979)
        for x in (1.12,3.61):
            p('track',x-.021,x+.021,.48,4.61,3.34,3.39)
            for d in (.94,2.07,3.49,4.37):
                p('lamp',x-.051,x+.051,d-.07,d+.07,3.251,3.34)
        self.cases(.24,5.64,4.88,6)
        # Face the left-hand case towards Sheffield Street.
        self.origin = self.point(.24,.50,0)
        self.u,self.v = self.v,-self.u
        self.angle = atan2(self.u.y,self.u.x)
        self.cases(0,3.98,0,4)
        self.edge(6)
        p('lining',.17,2.31,.186,.48,.07,.882)
        p('covers',.30,2.22,.207,.384,.884,1.134)
        p('lining',2.30,2.40,.17,1.42,.07,3.46)
        p('lining',2.40,3.60,1.37,1.45,.07,3.46)
        p('mat',2.4,3.54,.155,1.39,.07,.16)
        self.edge(1)
        p('track',1.63,2.94,1.87,2.57,.07,.754)
        p('oak',1.54,3.03,1.80,2.64,.754,.808)
        for x in (1.62,1.99,2.36,2.72):
            p('covers',x,x+.223,1.91,2.26,.808,.92)

    def cases(self, left, right, back, bays):
        p = self.panel
        p('lining',left,right,back-.38,back,.07,.73)
        for j in range(bays+1):
            x = left+.023+(right-left-.046)*j/bays
            p('lining',x-.023,x+.023,back-.329,back,.73,3.26)
        for j in range(9):
            z = .73+j*.31
            p('lining',left,right,back-.342,back,z,z+.031)
            if j!=8:
                p('spines',left+.041,right-.041,back-.286+(j%3)*.012,back-.01,z+.032,z+.301)

    def corner(self):
        self.edge(0)
        p = self.panel
        for a,b in ((.486,.605),(1.615,1.734)):
            p('lining',a,b,.018,.495,.069,3.015)
        p('lining',.54,1.68,.013,.494,2.935,3.025)
        p('floor',.59,1.63,.137,.50,.035,.07)
        p('mat',.619,1.601,.359,1.328,.07,.079)
        p('oak',1.553,1.608,.20,1.17,.087,2.935)
        p('handle',1.51,1.551,.963,.998,1.117,1.51)
        p('track',.98,1.24,-.353,-.19,3.34,3.512)
        p('lamp',1.007,1.213,-.389,-.332,3.342,3.457)

    def street(self):
        self.edge(1)
        p = self.panel
        # Both carts rest on the existing Yorkstone at z=.050, well outside
        # the wall and behind the line of the corner approach.
        for x in (.71,3.90):
            for sign in (-1,1):
                a=x+sign*.359
                self.tube('track','track',self.point(a-.032,-.65,.109),self.point(a+.032,-.65,.109),.059)
                p('handle',a-.04,a+.04,-.677,-.623,.113,.178)
                p('oak',a-.026,a+.026,-.834,-.457,.16,1.103)
            for row in range(3):
                h=.16+row*.311
                p('lining',x-.338,x+.338,-.844,-.459,h,h+.039)
                p('spines',x-.333,x+.333,-.811,-.519,h+.04,h+.294)
        for x in (1.16,2.23):
            for d in (-.796,-.343):
                p('track',x,x+.041,d,d+.042,.05,.855)
        p('track',1.16,2.27,-.795,-.754,.775,.855)
        p('track',1.16,2.27,-.343,-.301,.775,.855)
        p('oak',1.12,2.31,-.851,-.283,.855,.914)
        p('covers',1.149,2.285,-.807,-.48,.915,1.124)
        p('covers',1.174,2.271,-.472,-.311,.916,1.193)
        self.edge(0)
        p('limestone',.35,1.87,-.422,-.366,.042,.064)
        self.edge(6)
        # Flush border before the separate university door. Preserve the
        # surveyed rise and keep the original brick apron under the nosing.
        p('handle',2.415,3.33,-.222,-.20,.012,.032)

    def build(self):
        self.glass_finish('display_glass',.221)
        self.finish_material('lining',(.793,.758,.673))
        self.finish_material('floor',(.47,.281,.139),.61)
        self.finish_material('oak',(.538,.409,.223),.68)
        self.finish_material('mat',(.069,.053,.038))
        self.finish_material('track',(.121,.106,.091),.54,.09)
        self.finish_material('lamp',(1.,.875,.699),light=2.45)
        self.finish_material('handle',(.58,.58,.55),.34,.21)
        self.finish_material('olive',(.151,.137,.105),.57)
        self.finish_material('limestone',(.309,.307,.279),.88)
        self.painted('bindings',book_finish(),'Original illustrated book spines and face-out covers')
        self.materials['spines'] = self.materials['covers'] = self.materials['bindings']
        parts = [self.replace_finish(i,name,key) for i,(name,key) in enumerate(zip(
            self.replacements,('display_glass','display_glass','olive','handle','handle')))]
        # The opposite two panes share a legacy mesh but face away from
        # the bookshop. Keep their existing glazing and shadow policy.
        shop = parts[0].data
        assert len(shop.polygons)==24
        shop.materials.append(bpy.data.objects[self.archive[0]].data.materials[0])
        self.edge(1)
        for face in shop.polygons:
            face.material_index = int((face.center-self.origin).dot(self.v)>5)
        assert sum(p.material_index for p in shop.polygons)==12
        for pane in parts[:2]:
            pane.visible_shadow = False
        self.fit_out()
        self.corner()
        self.street()
        parts.extend(self.finish())
        for name in ('spines','covers'):
            mesh = bpy.data.objects[self.prefix+name].data
            for face in mesh.polygons:
                # Each run receives a different band of the same tiny atlas.
                row = face.index//6
                band = (row%6 if name=='spines' else 6+row%2)
                pts = [mesh.vertices[j].co for j in face.vertices]
                span = max((pts[1]-pts[0]).length,(pts[2]-pts[1]).length)
                start = (row*.391)%1
                self.uv_box(mesh,face,start,start+span/(3.95 if name=='spines' else 4.45),
                            (band+.015)/8,(band+.985)/8,1 if face.index%6 in (2,4) else 0)
        return parts

    def verify_fit(self):
        self.edge(0)
        assert abs(self.distance('mat',1.11,.75,1,-UP)-.921)<.001
        assert abs(self.distance('oak',1.11,.33,1.21,self.u)-.443)<.001
        self.edge(1)
        shop = bpy.data.objects[self.prefix+'shop_windows'].data
        assert sum(p.material_index==1 for p in shop.polygons)==12
        assert shop.materials[1]==bpy.data.objects[self.archive[0]].data.materials[0]
        for x in (.80,3.17):
            assert abs(self.distance('shop_windows',x,-1,1.4,self.v)-1.1375)<.002
            assert 5.58<self.distance('spines',x,-1,1.47,self.v)<5.63
        for x in (.71,3.90):
            for wheel in (x-.359,x+.359):
                assert abs(self.distance('track',wheel,-.65,0,UP)-.05)<.001
        self.edge(6)
        assert abs(self.distance('side_door',2.87,-1,1.5,self.v)-1.07)<.001
        return dict(retainedTriangles=self.retained(self.replacements),bookMap=self.check_image('bindings',book_finish()),
                    opening=1.01, cartCount=2, glassOpacity=.221, surveyedEntranceRise=.15)

class Curiosity(Storefront):
    code = 'OCS'
    archive = ('OCS306_heritage_display_boards','OCS306_shop_display_glass',
               'OCS_D3_lower_rendered_plinth',
               'OCS_D3_shop_window_dark_recess')
    sources = read(ROOT/'data/collections/ocs-exterior306/sources.json')['references']
    evidence = {'data/collections/ocs-exterior306/'+r['file']:r['url'] for r in sources if 'file' in r}
    references = (HANDBOOK+'#page=53',sources[-1]['url'])
    limits = ('The eight panels follow the LSE photograph published in June 2026. Print is represented '
              'by colour blocks, not a transcription. Reveal depths, gutter and stone joints are '
              'estimates. No use or contents are inferred for the space behind the right window.')

    def display(self):
        self.painted('interpretation',display_finish(),'Estimated layout of the LSE street exhibition panels')
        obj = self.replace_finish(0,'boards','interpretation')
        mesh = obj.data
        if not mesh.uv_layers:
            mesh.uv_layers.new(name='SurfaceUV')
        assert len(mesh.polygons)==48
        for face in mesh.polygons:
            col,row = divmod(face.index//6,2)
            self.uv_box(mesh,face,(col+.01)*.25,(col+.99)*.25,(row+.01)*.5,(row+.99)*.5)
        return obj

    def street(self):
        p = self.panel
        # The old base ran through both lower door panels 12 cm above
        # the street. Keep the stone thresholds and stop render at each jamb.
        for a,b in ((0,.28),(1.27,4.71),(5.62,7.176)):
            p('render',a,b,-.045,.115,.024,.67)
        for a,b in ((.28,1.27),(4.71,5.62)):
            p('foot',a,b,-.257,.14,.04,.14)
        # Cut flags over the missing seam at the eastern end of the street.
        p('joint',5.63,7.19,-.725,.012,-.058,.055)
        for i in range(4):
            x = 5.631+i*.389
            for j in range(2):
                d = -.72+j*.353
                p('flag' if (i+j)%3 else 'foot',x,x+.383,d,d+.347,.054,.062)
        # Thin recessed-looking channel and slotted grate. The line is broken
        # on either side of the grate so none of its surfaces are coplanar.
        for a,b in ((.1,3.199),(3.533,7.15)):
            p('joint',a,b,-1.393,-1.311,.043,.057)
            p('foot',a,b,-1.42,-1.396,.049,.061)
            p('foot',a,b,-1.308,-1.284,.049,.061)
        p('iron',3.2,3.532,-1.53,-1.18,.039,.058)
        for x in (3.205,3.355,3.509):
            p('bar',x,x+.018,-1.53,-1.18,.057,.063)
        for i in range(11):
            y = -1.526+.032*i
            p('bar',3.223,3.509,y,y+.015,.057,.062)

    def recesses(self):
        p = self.panel
        # The central boards remain just behind glass. Only the unprinted
        # bay and the short return have a deeper, shadowed recess.
        for a,b in ((1.43,3.69),(3.81,4.59)):
            p('recess',a,b,.08,.16,.69,2.22)
        self.lining(5.74,7.04,.765,2)
        self.edge(5)
        p('render',0,3.434,-.045,.115,.025,.67)
        self.lining(.22,3.1,.46,4)

    def lining(self, left, right, depth, divisions):
        p = self.panel
        p('recess',left,right,depth,depth+.084,.65,2.253)
        for x in (left,right-.038):
            p('recess',x,x+.038,.014,depth,.65,2.253)
        p('green',left,right,.009,depth,.629,.687)
        p('green',left,right,.011,depth,2.226,2.27)
        for i in range(1,divisions):
            x = left+(right-left)*i/divisions
            p('green',x-.019,x+.019,depth-.072,depth,.67,2.24)

    def build(self):
        self.finish_material('render',(.707,.67,.553),.82)
        self.finish_material('flag',(.412,.396,.368),.83)
        self.finish_material('foot',(.351,.34,.31),.86)
        self.finish_material('joint',(.188,.181,.167),.84)
        self.finish_material('iron',(.055,.053,.049),.79,.12)
        self.finish_material('bar',(.142,.136,.125),.6,.3)
        self.finish_material('green',(.064,.075,.057))
        self.finish_material('recess',(.073,.063,.052),.85)
        self.edge(4)
        self.street()
        self.recesses()
        # The retained shop glazing is a single sheet. Keep its surveyed
        # outline and clear only these panes, leaving the upper sash dark.
        mat = self.glass_finish('exhibition_glass',.236)
        mat['webClosedGlazing'] = False
        shader = mat.node_tree.nodes['Principled BSDF']
        shader.inputs['IOR'].default_value = 1.31
        glass = self.replace_finish(1,'street_glazing','exhibition_glass')
        glass.visible_shadow = False
        return [self.display(),glass]+self.finish()

    def verify_fit(self):
        self.edge(4)
        for x in (.78,5.17):
            assert abs(self.distance('foot',x,-.14,.1,-UP)-.06)<.001
        for x in (.11,1.79,4.1,6.77):
            assert abs(self.distance('render',x,-1,.131,self.v)-.955)<.001
        assert abs(self.distance('recess',6.21,-1,1.81,self.v)-1.765)<.001
        assert abs(self.distance('boards',2.47,-1,1.81,self.v)-1.0655)<.002
        assert abs(self.distance('iron',3.295,-1.333,1,-UP)-.942)<.001
        assert not bpy.data.objects['OCS306_upper_sash_glass'].hide_render
        assert not bpy.data.objects[self.prefix+'street_glazing'].visible_shadow
        return dict(retainedTriangles=self.retained(('boards','street_glazing')), displayPanels=8,
                    panelMap=self.check_image('interpretation',display_finish()),
                    shopfrontHeight=.67,keptThresholds=2)


BLENDER = ROOT/'result/blender'
PREVIOUS = BLENDER/'v365-verified'
OUTPUT = BLENDER/'v366-verified'
EDITION = EntranceEdition(
    366, PREVIOUS/'LSE_campus_detailed_v365.blend',
    '722cb973ff5e540ec49f5f63da02a7a295d3cf713cec3def8b5c3c9c6bdc5a4d',
    PREVIOUS/'stage365', OUTPUT/'LSE_campus_detailed_v366.blend', OUTPUT/'stage366',
    'Portsmouth Street bookshop windows, shared street-level display, Old Curiosity Shop and paving',
    (Bookshop,Curiosity),
)


def verify(edition=EDITION):
    # Derive the allowlist from the two deterministic recipes, independently
    # of the images actually found inside the file being checked.
    finishes = [('POR366_bindings.png', book_finish()), ('OCS366_interpretation.png', display_finish())]
    records = [dict(name=n, bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
               for n,raw in finishes]
    verify_entrances(edition, expected_images=records)


if __name__ == '__main__':
    build(EDITION)

"""Street front of Sardinia House. Keep the site survey, entry and room studies registered."""
import hashlib
from math import atan2, ceil, floor
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'web/tools'))
from integrate_campus284 import read
from refine_campus_entrances363 import EntranceEdition, UP, build, verify as verify_edition
from refine_portugal_offices368 import OfficeFront, lettering
from refine_portsmouth_shops366 import Canvas, HANDBOOK

BASE = ROOT/'result/blender'
PREVIOUS, OUTPUT = BASE/'v368-verified', BASE/'v369-verified'
STREET = next(b['rings'][0] for b in read(BASE/'site_geometry.json')['buildings']
              if b['code']=='SAR')[2:4]
GUIDE = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/sardinia-house'
PHOTOS = read(ROOT/'data/collections/sardinia-exterior306/sources.json')['registeredPhotographs']
SCHOOL = 'SAR_V102_school_name'


def school_letters(canvas):
    """Sample the existing raised type once. Keep the counters and case at a fraction of its mesh cost."""
    obj = bpy.data.objects[SCHOOL]
    assert obj.data.body == 'The London School of Economics and Political Science'
    mesh = obj.to_mesh()
    try:
        points = [v.co.xy for v in mesh.vertices]
        xmin, ymin = map(min,zip(*points))
        xmax, ymax = map(max,zip(*points))
        pts = [(16+992*(x-xmin)/(xmax-xmin),220+27*(y-ymin)/(ymax-ymin)) for x,y in points]
        for tri in mesh.loop_triangles:
            if tri.normal.z < .99:
                continue
            corners = [pts[i] for i in tri.vertices]
            for y in range(floor(min(v for _,v in corners)),ceil(max(v for _,v in corners))):
                intersections = [x+(u-x)*(y+.5-v)/(w-v)
                                 for (x,v),(u,w) in zip(corners,corners[1:]+corners[:1])
                                 if min(v,w)<=y+.5<max(v,w)]
                if len(intersections)==2:
                    left,right = sorted(round(i) for i in intersections)
                    canvas.rect(left,y,max(1,right-left),1,'372e2b')
        assert sum(row.count(55) for row in canvas.rows[220:248])>3600
    finally:
        obj.to_mesh_clear()


def graphics():
    atlas = Canvas(1024,256,'332e2b')
    atlas.rect(0,210,1024,46,'dfcfb5')
    school_letters(atlas)
    atlas.rect(0,152,56,56,'b31124')
    lettering(atlas,'LSE',7,161,3,5,'fff8ed')
    x = 64
    atlas.rect(x,148,132,58,'615346')
    atlas.rect(x+2,150,128,54,'242425')
    lettering(atlas,'SARDINIA',x+7,181,3,2,'eee3c9')
    lettering(atlas,'HOUSE',x+30,158,3,2,'eee3c9')
    for i in (x+4,x+125):
        for y in (152,198):
            atlas.rect(i,y,3,3,'b99a69')
    # Frosted film across the lower lights, with two small dark transfers above the privacy stripe.
    atlas.rect(201,148,134,57,'8b9da0')
    atlas.rect(201,149,134,2,'abb7b5')
    atlas.rect(201,199,134,2,'abb7b5')
    for x in (246,288):
        atlas.rect(x-3,177,7,8,'394549')
        atlas.rect(x-2,176,5,2,'394549')
        atlas.rect(x-1,175,3,2,'394549')
        atlas.rect(x-2,181,5,1,'c6c4b8')
        atlas.rect(x-6,172,13,1,'404a4b')
        atlas.rect(x-4,170,9,1,'4c5756')
    # Window coverings vary in drop, translucency and reflected colour. No photographs are embedded.
    for i,colour in enumerate(('576366','48545a','645d54','525e60','4c5756','596068','5f6867','414d51')):
        x = i*128
        atlas.rect(x,0,128,144,colour)
        atlas.rect(x,108,128,36,'273138',.52)
        atlas.rect(x,106,128,2,'d7cead',.53)
        atlas.rect(x+32+(i*23)%36,114,42,4,'fcf2d7',.84)
        for k in range(3):
            atlas.rect(x+6+k*40,0,37,79,'2e373b',.65)
            atlas.rect(x+8+k*40,49,33,1,'c6bfaf',.48)
            atlas.rect(x+8+k*40,24,33,1,'c6bfaf',.38)
        if i<6:
            drop=(16,38,66,27,51,9)[i]
            atlas.rect(x,144-drop,128,drop,'c6bfaa',.73)
            for y in range(144-drop,144,4):
                atlas.rect(x,y,128,1,'615f5b',.29)
            atlas.rect(x,142-drop,128,2,'e1d7c6',.8)
        else:
            atlas.rect(x,52,128,28,'c3cacf',.71)
            atlas.rect(x,77,128,1,'ece6db',.74)
            atlas.rect(x+60,59,8,11,'ad1629')
            atlas.rect(x+55,56,18,1,'643a37')
    # Staggered Yorkstone flags and iron tree surround, sharing the same UV set.
    # A texel here spans 12 mm across the street face but 51 mm across a course.
    # Coverage-weighted long joints prevent dark bands when the flags recede.
    atlas.rect(350,148,516,60,'a7a49b')
    for j in range(4):
        for k in range(-1,8):
            a,b=352+64*k+32*(j%2),150+14*j
            l,r=max(352,a),min(864,a+63)
            if l<r:
                if r<864:
                    atlas.rect(r,b,1,13,'7d7972')
                atlas.rect(l,b,r-l,13,('adaaa0','b5b1a6','b3aea3','b9b5aa','b2b0a7')[(j*7+k*3)%5])
    atlas.rect(880,149,140,55,'61584b')
    for x in range(881,1019,5):
        atlas.rect(x,150,2,53,'302f2b')
    return atlas.png()


class Sardinia(OfficeFront):
    code = 'SAR'
    archive = ('SAR298_retained_front_glass','SAR186_street_blinds','SAR186_window_shadow',
               'SAR298_retained_entrance_plaques',SCHOOL,'SAR_V102_school_name_fascia_stone')
    evidence = {p['path']:p['url'] for p in PHOTOS}
    evidence.update({
        'data/collections/cowdray333/property-handbook-2026.pdf':HANDBOOK+'#page=38',
        'data/collections/sar-entrance-298/hanging-sign-2017.jpg':
            'https://www.lse.ac.uk/International-History/Images/Misc/Sardinia-House-PORTRAIT.JPG',
        'data/collections/sar-entrance-298/entrance-2016.jpg':GUIDE})
    references = (GUIDE,)
    limits = ('The handbook publication year is not a photograph date. Street fittings, stone profiles, '
              'blind drops, desks and depth behind the sashes are visual estimates. The street tree '
              'retains its mapped position. The adjacent pale arches are outside the intervention.')

    def __init__(self, version):
        super().__init__(version)
        a,b = (Vector((*p,0)) for p in STREET)
        self.origin = (a+b)/2
        self.u = (b-a).normalized()
        self.v = self.u.cross(UP)
        self.angle = atan2(self.u.y,self.u.x)
        self.pitch = (b-a).length/5
        self.areas = []

    def stonework(self):
        # The existing dentils start at z=7.45. Leave a clean face below their projecting bed.
        self.panel('bathstone',-9.72,9.72,-.377,-.021,7.057,7.435)
        self.print(-7.88,7.88,-.393,7.069,7.422,(4,213,1016,40),.018)
        for s in (-1,1):
            c = 8.97*s
            self.print(c-.165,c+.165,-.402,7.081,7.411,(2,154,52,52),.028)
            c = 1.416*s
            self.print(c-.224,c+.224,-.103,1.528,1.776,(65,149,130,56),.087)
            self.panel('iron',c-.047,c+.047,-.132,-.021,1.246,1.376)
            self.panel('metal',c-.022,c+.022,-.147,-.124,1.302,1.35)
        self.print(-9.597,-8.978,-.108,2.242,2.564,(65,149,130,56),.094)
        # The lower tier alternates segmental and triangular hoods. The next tier has five straight gables.
        for i in range(-2,3):
            x = i*self.pitch
            self.panel('bathstone',x-1.386,x+1.386,-.382,-.073,14.858,14.999)
            self.plate('honey',[(x-1.336,14.982),(x,15.562),(x+1.336,14.982)],-.211,-.013)
            for s in (-1,1):
                self.plate('bathstone',[(x,15.524),(x,15.665),(x+s*1.456,15.034),
                                        (x+s*1.456,14.902)],-.361,-.151)
        self.panel('bathstone',-9.768,9.668,-.482,-.094,18.908,19.114)
        self.panel('honey',-9.746,9.672,-.327,-.001,18.736,18.924)
        for n in range(37):
            x = (n-18)*.517
            self.panel('bathstone',x-.073,x+.073,-.421,-.306,18.763,18.916)
        self.panel('bathstone',-9.77,9.72,-.422,.32,23.097,23.266)
        self.panel('slate',-9.706,9.671,-.026,.195,23.258,23.322)

    def recesses(self):
        # The 30 retained panes define the front of the rooms. Recesses end behind the sashes
        # instead of filling the reveals, so that head-on and grazing sight lines differ.
        for floor,(bottom,top) in enumerate(((4.65,7.05),(8.49,10.88),(12.32,14.71),
                                              (16.15,18.55),(19.99,22.38))):
            for bay in range(-2,3):
                x=bay*self.pitch
                col=(floor*3+bay*5)%6
                self.print(x-1.94,x+1.94,.895,bottom-.47,top+.47,(128*col+2,2,124,140))
        for bay in (-2,-1,1,2):
            x=bay*self.pitch
            self.print(x-1.66,x+1.66,1.614,.06,3.67,(128*(6+bay%2)+2,2,124,140))
            self.panel('oak',x-1.32,x+1.32,.53,1.304,1.388,1.443)
            self.panel('iron',x-.31,x+.31,.805,.86,1.597,1.978)
            self.panel('metal',x-.034,x+.034,.833,.871,1.434,1.62)
            self.panel('plaster',x-1.481,x+1.481,.336,1.674,3.286,3.406)
            self.panel('light',x-.61,x+.61,.774,1.127,3.247,3.299)
            self.print(x-1.162,x+1.162,.115,1.526,2.276,(202,149,132,54),.046)
        self.panel('felt',-.723,.723,.372,.411,2.671,3.096)
        self.panel('light',-.395,.395,.541,.758,2.536,2.569)

    def pavement(self):
        # Match the short approach toe at the centre and grade up to the raised pavement.
        # Outer slabs share the same slope, without a vertical step across the doorway.
        for a,b in ((-9.63,-.7),(-.7,.7),(.7,9.63)):
            self.panel('flags',a,b,-2.026,-.909,-.067,.037)
            vertices,_=self.batches[('flags','flags')]
            for i in range(len(vertices)-8,len(vertices)):
                q=Vector(vertices[i])
                if q.z>0 and (q-self.origin).dot(self.v)>-1.:
                    vertices[i]=(q.x,q.y,-.049)
        self.horizontal = len(self.areas)
        for x in (-6.42,0,6.42):
            self.panel('print',x-3.21,x+3.21,-4.862,-2.026,-.059,.037)
            self.areas.append((352,150,512,56))
        self.panel('print',-.623,.751,-4.801,-3.801,.031,.052)
        self.areas.append((881,150,138,51))
        self.panel('kerb',-9.665,9.665,-5.041,-4.85,-.057,.046)
        for x in (-8.614,-7.427,-6.24,-5.053):
            loop=[(x-.393,.02),(x-.393,.691),(x-.29,.807),
                  (x+.29,.807),(x+.393,.691),(x+.393,.02)]
            for (a,z),(b,h) in zip(loop,loop[1:]):
                self.slim_rod('iron',(a,-4.41,z),(b,-4.41,h),.028)

    def build(self):
        self.painted('print',graphics(),'School name, street plates, blinds, flags and grate')
        self.glass_finish('sash_glass',.244)
        self.finish_material('bathstone',(.71,.641,.508))
        self.finish_material('honey',(.542,.432,.29))
        self.finish_material('slate',(.091,.117,.134))
        self.finish_material('flags',(.467,.446,.398))
        self.finish_material('kerb',(.353,.341,.315))
        self.finish_material('iron',(.021,.029,.035),.49,.24)
        self.finish_material('metal',(.276,.287,.282),.35,.47)
        self.finish_material('oak',(.272,.141,.061))
        self.finish_material('plaster',(.646,.611,.536))
        self.finish_material('felt',(.303,.402,.425))
        self.finish_material('light',(1.,.835,.578),light=1.62)
        glass=self.replace_finish(0,'sash_glass','sash_glass')
        glass.visible_shadow=False
        self.stonework()
        self.recesses()
        self.pavement()
        parts=self.finish()
        mesh=bpy.data.objects[self.prefix+'print'].data
        assert len(mesh.polygons)==6*len(self.areas)
        for face in mesh.polygons:
            i,side=divmod(face.index,6)
            x,y,w,h=self.areas[i]
            horizontal=i>=self.horizontal
            if side==(1 if horizontal else 3):
                self.uv_box(mesh,face,x/1024,(x+w)/1024,y/256,(y+h)/256,3 if horizontal else 2)
            else:
                self.uv_box(mesh,face,.339,.34,.615,.617)
        return [glass,*parts]

    def verify_fit(self):
        triangles=self.retained(('sash_glass',))
        assert abs(self.distance('print',.22,-1,7.235,self.v)-.607)<.001
        assert abs(self.distance('bathstone',.123,-1,15.549,self.v)-.639)<.001
        assert abs(self.distance('sash_glass',3.73,-1,2.052,self.v)-1.0625)<.001
        assert abs(self.distance('print',3.73,-1,2.052,self.v)-1.115)<.001
        assert abs(self.distance('print',3.73,-1,16.963,self.v)-1.895)<.001
        assert abs(self.distance('oak',3.96,.723,2.17,-UP)-.727)<.001
        assert abs(self.distance('print',-6.23,-3.43,1,-UP)-.963)<.001
        assert abs(self.distance('print',-.31,-4.35,1,-UP)-.948)<.001
        assert abs(self.distance('kerb',-6.259,-4.924,1,-UP)-.954)<.001
        return dict(retainedTriangles=triangles,streetWindows=4,sashWindows=25,upperPediments=5,
                    cycleStands=4,letterBand=True,map=self.check_image('print',graphics()))


EDITION=EntranceEdition(
    369, PREVIOUS/'LSE_campus_detailed_v368.blend',
    'd6eed9f3cb4d5e9150d3c3b8e107b6313e39138bf0908fea0c9c241c32cd9acc',
    PREVIOUS/'stage368', OUTPUT/'LSE_campus_detailed_v369.blend', OUTPUT/'stage369',
    'Sardinia House, lettered frieze, sash glazing, stone window heads and Sardinia Street footway',
    (Sardinia,),
)


def verify():
    # The old glyph contours remain an editable part of the source archive.
    bpy.ops.wm.open_mainfile(filepath=str(EDITION.base),load_ui=False)
    raw=graphics()
    verify_edition(EDITION,expected_images=[dict(name='SAR369_print.png',bytes=len(raw),
                                                 sha256=hashlib.sha256(raw).hexdigest())])


if __name__=='__main__':
    build(EDITION)

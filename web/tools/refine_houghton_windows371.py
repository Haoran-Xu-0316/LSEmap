"""Resolve the street-facing window rhythm of Old Building on Houghton Street.

Set out every frame on the registered glazing, including the two different wall
normals at the entrance. The south elevation supplies the sash divisions, the
photographs the paint and planting. Nothing here defines an interior room.
"""
import hashlib
from math import atan2, cos, sin, tau
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'web/tools'))
from refine_campus_entrances363 import EntranceEdition, UP, build, verify as verify_edition
from refine_portsmouth_shops366 import Canvas, Storefront

BASE = ROOT/'result/blender'
PREVIOUS, OUTPUT = BASE/'v370-verified', BASE/'v371-verified'
SOUTH = 'https://idoxpa.westminster.gov.uk/online-applications/files/97633D2FC04D7E918333D7F9B365101F/pdf/22_08664_FULL-EXISTING___STRIP_OUT_SOUTH_ELEVATION-7612991.pdf'
HANDBOOK = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=32'
PANES = 'OLD351_Houghton_recessed_glass'
REVEALS = 'OLD351_Houghton_window_recesses'
STEEL = ('OLD_D5_houghton112_middle_blue', 'OLD_D5_houghton112_corner_blue')
NOTICES = 'HOUGHTON262_notice_cabinet_inserts'
OLD_GREEN = 'OLD259_Houghton_window_box_planting'
# The first five axes of both storeys can be read from the September 2026 photo.
BOXES = (*range(16,21), *range(26,31))
# Half-open ranges in the registered window mesh, from the arch to the corner.
COURSES = ((16,26,5),(26,36,5),(36,45,4),(45,54,3),(54,64,2),
           (64,68,5),(68,72,8),(72,76,4),(76,80,4),(80,84,2))


class Bay:
    def __init__(self, pane, face):
        corners = [pane.matrix_world @ pane.data.vertices[i].co for i in face.vertices]
        width = (corners[1]-corners[0]).length
        self.n = (pane.matrix_world.to_3x3().inverted().transposed() @ face.normal).normalized()
        self.u = UP.cross(self.n).normalized()
        self.base = sum(corners,Vector()) / 4
        self.base.z = min(v.z for v in corners)
        self.w = 2*max((v-self.base).dot(self.u) for v in corners)
        self.h = max(v.z for v in corners)-self.base.z
        assert abs(self.n.z)<.0001 and self.n.x>.87 and self.n.y<-.44
        assert .66<self.w<1.55 and 1.35<self.h<3.82 and width>0

    def point(self, x, depth, z):
        return self.base + self.u*x + self.n*depth + UP*z


def windows():
    src = bpy.data.objects[PANES]
    assert len(src.data.polygons)==84
    return [Bay(src,face) for face in src.data.polygons]


def draw_notices(canvas):
    """Four small printed inserts. The separate Welcome to LSE letters stay in place."""
    for i,tone in enumerate(('edc73d','edeae0','8b2834','223a50')):
        x, y = 96*i, 512
        def paint(dx,dy,width,height,colour):
            canvas.rect(x+dx,y+dy,width,height,colour)
        paint(0,0,96,144,tone)
        # The far three cases are only legible as fields of colour in the
        # reference. Use architectural motifs, not invented event listings.
        if i==0:
            for row in range(55):
                left = min(91,int(row*1.75))
                paint(left,row,96-left,1,'b42323')
                if row<36:
                    left = int(row*2.64)
                    paint(left,row,96-left,1,'273e4a')
        else:
            paper = ('','243c50','f1dcc0','e4decf')[i]
            accent = ('','9a2a25','572438','bd4032')[i]
            paint(9,115,55,7,paper)
            paint(9,108,31,3,paper)
            paint(76,121,12,12,accent)
            for row in range(68):
                dx = round((max(0,33**2-max(0,row-34)**2))**.5)
                paint(48-dx,20+row,2*dx,1,paper)
                if i==2:
                    dx = round((max(0,22**2-max(0,row-34)**2))**.5)
                    paint(48-dx,20+row,2*dx,1,accent)
            if i==1:
                paint(16,20,31,30,accent)
                paint(49,20,31,43,'b4a387')
            if i==3:
                for j in range(4):
                    paint(16+j*16,20,10,31+8*j,accent)
            paint(9,9,77,3,paper)


def printed_inserts(front):
    obj = bpy.data.objects[NOTICES]
    mesh = StripMesh()
    for face in obj.data.polygons:
        if face.area>.81 and face.normal.x>.87:
            mesh.face(*(obj.matrix_world @ obj.data.vertices[k].co for k in face.vertices))
    assert len(mesh.faces)==4
    obj = mesh.object(front,'notice_inserts','lining')
    obj.data.uv_layers.new(name='SurfaceUV')
    for i,face in enumerate(obj.data.polygons):
        u = UP.cross(face.normal).normalized()
        uv = []
        for k in face.vertices:
            delta = obj.data.vertices[k].co-face.center
            uv.append((96*i+(94 if delta.dot(u)>0 else 2),512+(142 if delta.z>0 else 2)))
        place_uv(obj.data,face,uv)
    return obj


def lining_image():
    """Sixteen daylight conditions, with separate swatches for roller shades and jambs."""
    sheet = Canvas(384,656,'343339')
    draw = sheet.rect
    shades = ('aaab9f','848d8b','b9b6a8','909285','b6ae98','898e88')
    tones = ('484845','4e5955','504d47','343e41','464642','5a5b53','525248','323b3d')
    for i in range(16):
        x,y = i%4*96,i//4*104
        warm = i in (2,7,12)
        draw(x,y,96,104,'b69668' if warm else tones[i%8])
        draw(x+4,y+4,88,76,'2d302e',.19)
        draw(x+6,y+78,84,23,'ffdda3' if warm else 'aba99a',.63)
        draw(x+7,y+76,82,2,'231f1c',.36)
        if i%3!=1:
            draw(x+16+(i*7)%32,y+83,29,3,'fff3ce' if warm else 'eee8d7')
            draw(x+18+(i*7)%32,y+81,25,2,'ffe4b1',.24)
        reveal = 53 if i%2 else 14
        draw(x+reveal,y+13,26,61,'121d20',.46)
        draw(x+reveal+2,y+15,20,56,'ffe2a1' if warm else '8b9693',.29)
        if i in (1,3,4,9,11,14):
            # A partial curtain on the far side of the return.
            start = x+(7 if i%2 else 55)
            for j in range(0,34,4):
                draw(start+j,y+8,4,83,shades[i%6],.95)
                draw(start+j,y+8,1,83,'4b4947',.46)
        if i%4!=3:
            draw(x+10,y+21,77,3,'98876b')
            draw(x+18,y+23,3,9,'222320')
            draw(x+12,y+28,21,14,'24282a')
            for j in range(5):
                draw(x+56+j*4,y+24,3,8+((i+j)*7)%10,('c8b79c','633e30','505248')[j%3])
        for j in range(0,10,2):
            draw(x+j,y,2,104,'161615',.55-j*.05)
            draw(x+94-j,y,2,104,'161615',.55-j*.05)
            draw(x,y+j,96,2,'0d171a',.64-j*.053)
            draw(x,y+102-j,96,2,'101314',.66-j*.04)
    for i,tone in enumerate(shades):
        x = 64*i
        draw(x,416,64,64,tone)
        for j in range(4,62,4):
            draw(x,416+j,64,1,'5d5a4f',.16)
        draw(x,418,64,2,'4f514c')
    for i in range(32):
        draw(0,480+i,384,1,'979387',.12+.018*i)
    draw_notices(sheet)
    return sheet.png()


def place_uv(mesh, poly, uv):
    for loop,(x,y) in zip(poly.loop_indices,uv,strict=True):
        mesh.uv_layers.active.data[loop].uv = (x/384,y/656)


class StripMesh:
    """Open backs on the steel sections and the hidden underside of the foliage."""
    def __init__(self):
        self.points, self.faces, self.slots = [], [], []

    def face(self, *pts, slot=0):
        start = len(self.points)
        self.points.extend(pts)
        self.faces.append(tuple(range(start,start+len(pts))))
        self.slots.append(slot)

    def object(self, front, suffix, *materials):
        name = front.prefix+suffix
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points,[],self.faces)
        for key in materials:
            mesh.materials.append(front.materials[key])
        for f,slot in zip(mesh.polygons,self.slots,strict=True):
            f.material_index = slot
        mesh.update()
        assert not mesh.validate()
        obj = bpy.data.objects.new(name,mesh)
        front.collection.objects.link(obj)
        return obj

    def folded(self, a, b, width, normal, front, back):
        side = (b-a).normalized().cross(normal)*(width/2)
        offset = normal*front
        corners = (a+side+offset,b+side+offset,b-side+offset,a-side+offset)
        self.face(*corners)
        ret = (back-front)*normal
        for i,j in ((0,1),(2,3)):
            self.face(corners[j],corners[i],corners[i]+ret,corners[j]+ret)


def steel_grid(bays, first, end):
    frame = StripMesh()
    for start, stop, rows in COURSES:
        if start<first or stop>end:
            continue
        for bay in bays[start:stop]:
            w,h,p = bay.w/2,bay.h,bay.point
            for i in range(5):
                rim = i in (0,4)
                half = .05 if rim else .052 if i==2 else .024
                x = (i-2)*((w-.025) if rim else w)/2
                frame.folded(p(x,0,0),p(x,0,h),half,bay.n,.084 if rim else .092 if i==2 else .054,.004)
            for j in range(rows+1):
                rim = j in (0,rows)
                split = j==round(.6*rows) and rows>=4
                z = h*j/rows
                frame.folded(p(-w+.05,0,z),p(w-.05,0,z),.052 if rim or split else .023,
                             bay.n,.079 if rim else .087 if split else .061,.005)
    return frame

def greenery(bays):
    """Low crowns, small shoots and hanging sprays, with daylight on the upper leaves."""
    mesh, rng = StripMesh(), Random(371)
    for i in BOXES:
        bay = bays[i]
        p = bay.point
        for j in range(8):
            x = (j-3.5)*.14 + rng.uniform(-.028,.028)
            y = rng.uniform(.31,.396)
            z = rng.uniform(.208,.301)
            radius = rng.uniform(.122,.168)
            high = rng.uniform(.09,.173)
            ring = []
            for k in range(6):
                angle = -tau*k/6
                ring.append(p(x+radius*cos(angle),y+.138*sin(angle),z+rng.uniform(-.04,.03)))
            for k in range(6):
                a,b = ring[k],ring[(k+1)%6]
                mesh.face(a,b,p(x+.032,y,z+high),slot=1 if (j+k)%4 else 0)
                mesh.face(b,a,p(x,.34,.105))
            # One spray arcs over the metal lip. Alternating blades prevent a
            # continuous flat lower edge when seen along the street.
            length = rng.uniform(.15,.36)
            prev = p(x,.346,z+.022)
            for k in range(6):
                t = (k+1)/6
                cx = x+.045*sin(j+2*t)
                cy = .415+.148*sin(t*1.99)
                cz = .235+.069*sin(t*3.2)-length*t*t
                mid = p(cx,cy,cz)
                end = p(cx+.01,cy+.026,cz-.043)
                for sign in (1,-1):
                    branch = p(cx+sign*(.061-.024*t),cy+.037,cz+.019*sign)
                    a,b = (prev,branch) if sign==-1 else (branch,prev)
                    mesh.face(a,b,end,slot=int(rng.random()<.31))
                prev = mid
            for k in range(3):
                x0 = x+rng.uniform(-.085,.07)
                top = p(x0+rng.uniform(-.08,.066),y+.071,z+high+rng.uniform(-.021,.052))
                mesh.face(p(x0-.032,y+.022,z+.02),p(x0+.031,y+.07,z+.033),top,slot=1)
    return mesh


def fluted_panels(bays):
    """Fold the visible apron under the ten long-wall sills, clear of the string course."""
    mesh = StripMesh()
    for bay in bays[16:26]:
        p = bay.point
        profile = [(-.626,.073),(-.626,.164)]
        for i in range(9):
            x = (i-4)*.13
            profile.extend([(x-.043,.164),(x-.029,.121),(x+.029,.121),(x+.043,.164)])
        profile.extend([(.626,.164),(.626,.073)])
        for (x,y),(u,v) in zip(profile,profile[1:]):
            mesh.face(p(x,y,-.636),p(u,v,-.636),p(u,v,-.133),p(x,y,-.133))
    return mesh


class Houghton(Storefront):
    code = 'OLD'
    archive = (PANES, REVEALS, *STEEL, OLD_GREEN, NOTICES)
    evidence = {
        'data/collections/old-roof-2024/existing-south.pdf': SOUTH,
        'data/collections/campus-photo-evidence-2026/old-houghton-2026-09-21-2848860537-preview.jpg':
            'https://www.shutterstock.com/image-photo/london-uk-sep-21-2026-female-2848860537',
        'data/建筑图片/OLD_Old Building/01_建筑实拍/campus_photos_round2_OLD_old_webbyates_06.jpg':
            'https://webbyates.com/projects/the-old-building/',
        'data/collections/cowdray333/property-handbook-2026.pdf': HANDBOOK,
    }
    references = ['https://www.lse.ac.uk/PBS/People/Visiting-Appointments']
    limits = ('The 2022 south elevation informs the grid only. Existing opening positions and heights are retained. '
              'Steel sizes, planting extent, apron profile, non-text poster designs, blinds, lighting and reflected colour are estimates. '
              'The recesses represent a street view, not surveyed rooms or a direct view into an interior study.')

    def reline(self, bays):
        self.painted('lining',lining_image(),'Estimated views through the Houghton Street sash windows')
        liner = self.replace_finish(1,'reveals','lining')
        mesh = liner.data
        assert len(mesh.polygons)==420 and not mesh.uv_layers
        mesh.uv_layers.new(name='SurfaceUV')
        curtains = StripMesh()
        swatches = []
        for i,bay in enumerate(bays):
            style = (i*7+i//6+4)%16
            if i==2:
                style = 2   # warm window immediately left of the arch
            x,y = (style%4)*96,(style//4)*104
            for side in range(5):
                face = mesh.polygons[5*i+side]
                uv = []
                for k in face.vertices:
                    point = liner.matrix_world @ mesh.vertices[k].co - bay.base
                    if not side:
                        u = .5+point.dot(bay.u)/bay.w
                        uv.append((x+4+u*88,y+4+point.z/bay.h*96))
                    else:
                        uv.append((60+side*20,510+point.dot(bay.n)*94))
                place_uv(mesh,face,uv)
            if i<4 or i%5 in (0,3):
                continue
            w,h = bay.w/2-.011,bay.h-.012
            bottom = h*(.38+.126*((i*3)%5))
            p = bay.point
            curtains.face(p(-w,-.116,bottom),p(w,-.116,bottom),p(w,-.116,h),p(-w,-.116,h))
            left = (i*5+i//4)%6*64+2
            swatches.append(((left,418),(left+60,418),(left+60,477),(left,477)))
        shades = curtains.object(self,'shades','lining')
        shades.data.uv_layers.new(name='SurfaceUV')
        for f,uv in zip(shades.data.polygons,swatches,strict=True):
            place_uv(shades.data,f,uv)
        return [liner,shades]

    def troughs(self,bays):
        self.finish_material('iron',(.028,.029,.021),.49,.25)
        # The original eight planters remain. Complete the fifth axis on both floors.
        for i in (20,30):
            bay = bays[i]
            self.origin,self.u,self.v = bay.base,bay.u,-bay.n
            self.angle = atan2(self.u.y,self.u.x)
            self.panel('iron',-.546,.546,-.445,-.205,0,.125)
            for d in (.205,.427):
                self.panel('iron',-.546,.546,-d-.018,-d,.125,.16)
            for end in (-.546,.528):
                self.panel('iron',end,end+.018,-.427,-.223,.125,.16)
        return self.finish()

    def build(self):
        bays = windows()
        glass = self.reglaze('glass',.325)
        glass['webGeometrySource'] = PANES
        # One surface per opening. Model a thin sheet in Cycles as well.
        mat = self.materials['glass']
        mat['webClosedGlazing'] = False
        shader = mat.node_tree.nodes['Principled BSDF']
        shader.inputs['IOR'].default_value = 1.065
        shader.inputs['Base Color'].default_value = (.69,.774,.783,1)
        self.finish_material('steel',(.018,.059,.133),.33,.29)
        self.finish_material('portland',(.586,.546,.482),.79)
        self.finish_material('ivy',(.047,.089,.021),.91)
        self.finish_material('new_leaf',(.146,.204,.037),.84)
        return [
            glass,*self.reline(bays),
            steel_grid(bays,16,64).object(self,'sashes','steel'),
            steel_grid(bays,64,84).object(self,'corner','steel'),
            greenery(bays).object(self,'planting','ivy','new_leaf'),
            fluted_panels(bays).object(self,'aprons','portland'),
            *self.troughs(bays),printed_inserts(self),
        ]

    def verify_fit(self):
        same = self.retained(('glass','reveals'))
        bays = windows()
        assert same==1008
        def tree(*names):
            vertices,faces = [],[]
            for key in names:
                obj = bpy.data.objects[key if key.startswith(('OLD','HOUGHTON')) else self.prefix+key]
                assert not obj.hide_render
                offset = len(vertices)
                vertices.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
                faces.extend([i+offset for i in p.vertices] for p in obj.data.polygons)
            return BVHTree.FromPolygons(vertices,faces)
        steel = tree('sashes','corner')
        glass, lining = tree('glass'),tree('reveals','shades')
        leaves = tree('planting')
        tubs = tree('iron','OLD259_Houghton_window_boxes')
        stone = tree('aprons')
        def depth(bay,mesh,x,z):
            hit = mesh.ray_cast(bay.point(x,1,z),-bay.n,1.6)[3]
            return None if hit is None else 1-hit
        prints = tree('notice_inserts')
        covers = tree('HOUGHTON262_notice_cabinet_clear_covers')
        offsets = []
        for bay in bays[16:20]:
            front = depth(bay,covers,0,-1.73)
            rear = depth(bay,prints,0,-1.73)
            assert .056<front-rear<.059
            offsets.append(round(front-rear,4))
        samples = cover = clear = frame_hits = 0
        for i,bay in enumerate(bays):
            for u in (-.375,-.125,.125,.375):
                for v in (.18,.47,.79):
                    x,z = u*bay.w,v*bay.h
                    assert abs(depth(bay,glass,x,z))<.0001
                    back = depth(bay,lining,x,z)
                    assert -.29<back<-.1,(i,back)
                    samples += 1
                    if back>-.15:
                        cover += 1
                    else:
                        clear += 1
            if i<16:
                continue
            rows = next(count for lo,hi,count in COURSES if lo<=i<hi)
            for u in (-.25,0,.25):
                at = depth(bay,steel,u*bay.w,.43*bay.h)
                assert .05<at<.10
                frame_hits += 1
            for j in range(rows):
                if j:
                    assert .05<depth(bay,steel,.126*bay.w,j*bay.h/rows)<.10
                    frame_hits += 1
                for x in (-.375,-.125,.125,.375):
                    assert depth(bay,steel,x*bay.w,(j+.5)*bay.h/rows) is None
            if i in BOXES:
                assert abs(depth(bay,tubs,0,.08)-.445)<.0002
                assert any(depth(bay,leaves,x,.22) is not None for x in (-.3,0,.3))
            if 16<=i<26:
                low,high = (depth(bay,stone,x,-.36) for x in (0,.053))
                assert .11<low<.13 and .16<high<.17
        assert samples==1008 and min(cover,clear)>100
        lighter = {self.prefix+k:v for k,v in zip(('sashes','corner','planting','notice_inserts'),self.archive[2:],strict=True)}
        for new,old in lighter.items():
            assert len(bpy.data.objects[new].data.loop_triangles)<len(bpy.data.objects[old].data.loop_triangles)
        return dict(retainedTriangles=same,lighterReplacements=lighter,windows=len(bays),reframed=68,
                    windowBoxes=len(BOXES),aprons=10,noticeGaps=offsets,frameSamples=frame_hits,paneChecks=samples,
                    shadeHits=cover,liningHits=clear,finish=self.check_image('lining',lining_image()))


EDITION = EntranceEdition(
    371, PREVIOUS/'LSE_campus_detailed_v370.blend',
    'bec7d76c0037130dd00ebb3465a6df112ebfd889b103302faf11a7dcb0b21ad5',
    PREVIOUS/'stage370', OUTPUT/'LSE_campus_detailed_v371.blend', OUTPUT/'stage371',
    'Old Building, Houghton Street steel windows, shaded reveals, planted sills and notice cases',
    (Houghton,),
)


def verify():
    raw = lining_image()
    verify_edition(EDITION,expected_images=[
        dict(name='OLD371_lining.png',bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    ])


if __name__=='__main__':
    build(EDITION)

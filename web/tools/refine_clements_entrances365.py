"""Connect street-level glazing, thresholds and entrance halls at PEL, STC and SAL.

All dimensions are metres. Local x increases to the pedestrian's right and y
points into the building. The original free-standing studies remain intact.
"""
from math import atan2, cos, radians, sin, tau
from pathlib import Path
import sys

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from refine_campus_entrances363 import EntranceEdition, UP, build, verify
from refine_kingsway_entrances364 import GlazedFrontage
from refine_pel_interior331 import desk_and_seating, ENTRY_WIDTH, ENTRY_HEIGHT
from refine_sal_structure221 import registration
from refine_stc_lane336 import StreetFace
from integrate_campus284 import read

ACCESS = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/'


class Lobby(GlazedFrontage):
    """Build in facade space and apply a single rigid transform to each batch."""

    def slab(self, key, x0, x1, y0, y1, z0, z1):
        assert x0 < x1 and y0 < y1 and z0 < z1
        self.box(key, key, ((x0+x1)/2, (y0+y1)/2, (z0+z1)/2), (x1-x0, y1-y0, z1-z0))

    def place(self):
        for vertices, _ in self.batches.values():
            vertices[:] = [self.point(*p)[:] for p in vertices]
        return self.finish()

    def finishes(self):
        self.finish_material('alloy', (.43,.433,.42), .34, .63)
        self.finish_material('trim', (.047,.049,.048), .4, .28)
        self.finish_material('lining', (.708,.683,.619))
        self.finish_material('limestone', (.37,.356,.32), .81)
        self.finish_material('mat', (.052,.057,.06), .93)
        self.finish_material('lamp', (1.,.864,.654), light=2.4)

    def fall(self, key, a, b, y0, y1, low, high, bottom):
        vertices = [(x,y,bottom) for y in (y0,y1) for x in (a,b)]
        vertices += [(x,y,z) for y,z in ((y0,low),(y1,high)) for x in (a,b)]
        faces = [(0,2,3,1),(4,5,7,6),(0,1,5,4),(1,3,7,5),(3,2,6,7),(2,0,4,6)]
        self.add(key, key, vertices, faces)


class Pethick(Lobby):
    code = 'PEL'
    center = (111.9377289,-90.8249512)
    axis = (-.81864852,.57429498)
    archive = (
        'PEL238_GLASS181_PEL_D5_entry61_back_glass_glass',
        'PEL238_GLASS181_PEL_D5_entry61_revolving_glass',
        'PEL238_PEL_D5_entry61_revolving_post_silver',
        'PEL238_PEL_D5_entry61_side_door_handle_silver',
        'PEL238_PEL_D5_entry61_entry_mullion_silver',
        'PEL_D5_entry61_entry_transom_silver',
    )
    evidence = {
        'data/建筑图片/PEL_Pethick-Lawrence House/01_建筑实拍/exteriors_lse_estate_023.jpg':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/Pethick-Lawrence-web.jpg',
    }
    references = (ACCESS+'pethick-lawrence-house-tower-3',)
    limits = ('Exterior image undated. Door sizes, counter and lift use the existing reception study. '
              'Drum curvature, floor slope, wall depths, lighting and bollard spacing are estimates.')
    # Register the independent reception study on the accessible door centre.
    offset = (.40, -.098, .11)

    def drum(self):
        # Leave a real gap between the two banks of curved glazing. Three
        # independent moving leaves meet a central shaft, not a solid rear wall.
        x,y,z = self.offset
        x -= 1.49
        y += .165
        self.tube('alloy','alloy',(x,y,z),(x,y,z+2.09),.026)
        outline = [(x+.828*cos(tau*i/24), y+.828*sin(tau*i/24)) for i in range(24)]
        self.prism('alloy','alloy',outline,z+ENTRY_HEIGHT-.185,.21)
        for start in (21,201):
            a = [radians(start+138*i/8) for i in range(9)]
            arc = [(x+.784*sin(t),y+.784*cos(t)) for t in a]
            for (x0,y0),(x1,y1) in zip(arc,arc[1:]):
                angle = atan2(y1-y0,x1-x0)
                for key,width,ht,mid in [('drum_glass',.014,2.03,1.055),('alloy',.034,.04,.045)]:
                    self.box(key,key,((x0+x1)*.5,(y0+y1)*.5,z+mid),
                             (.2353,width,ht),angle)
            for xx,yy in (arc[0],arc[-1]):
                self.box('alloy','alloy',(xx,yy,z+1.052),(.039,.039,2.06))
        for degrees in (29,149,269):
            a = radians(degrees)
            u,v = cos(a),sin(a)
            for h in (.054,2.046):
                self.box('trim','trim',(x+.378*u,y+.378*v,z+h),(.702,.034,.047),a)
            self.box('trim','trim',(x+.726*u,y+.726*v,z+1.05),(.032,.034,2.026),a)
            self.box('drum_glass','drum_glass',(x+.369*u,y+.369*v,z+1.05),(.683,.015,1.955),a)

    def glazing(self):
        p = self.slab
        x,y,z = self.offset
        left, right = x-ENTRY_WIDTH/2, x+ENTRY_WIDTH/2
        head = z+ENTRY_HEIGHT
        for a,b in ((-2.31,-2.25),(-1.909,-1.858),(left-.064,left),(right,right+.064),
                    (1.562,1.612),(2.25,2.31)):
            p('trim',a,b,y-.048,y+.048,z,3.08)
        for a,b in ((-2.25,-1.909),(-.32,left-.064),(right+.064,1.562),(1.612,2.25)):
            p('door_glass',a,b,y-.009,y+.009,z+.04,head)
            p('trim',a,b,y-.029,y+.029,z,z+.04)
        # Align the new transom with the two retained yellow reveals.
        p('trim',-2.25,2.25,y-.051,y+.051,head,head+.069)
        p('door_glass',-2.25,2.25,y-.009,y+.009,head+.069,3.04)
        p('trim',-2.25,2.25,y-.039,y+.039,3.04,3.082)
        # Accessible door shown open outwards as in the independent study.
        p('door_glass',right-.027,right-.005,y-1.013,y-.057,z+.066,head-.071)
        for d in (y-1.033,y-.036):
            p('trim',right-.043,right+.019,d-.024,d+.024,z+.02,head-.021)
        for h in (z+.02,head-.071):
            p('trim',right-.04,right+.016,y-1.01,y-.059,h,h+.05)
        p('alloy',right+.025,right+.052,y-.99,y-.962,.979,1.411)
        for h in (1.,1.363):
            p('alloy',right-.009,right+.04,y-.99,y-.962,h,h+.025)
        p('alloy',left,right,y-.055,y+.061,z,z+.01)
        self.drum()

    def hall(self):
        # Reuse the actual counter profiles and linked seating positions. The
        # exterior only needs volumes visible through the glass, not the fixings.
        finishes = {'pale_oak':'oak', 'counter_surface':'lining', 'dark_reveal':'mat',
                    'seat_fabric':'seat', 'dark_aluminium':'trim'}
        before = set(self.batches)
        desk_and_seating(self)
        for family,mat in sorted(set(self.batches)-before):
            verts,faces = self.batches.pop((family,mat))
            if family == 'veneered_counter_panel_joints' or mat not in finishes:
                continue
            placed = [(x+.40,y-.098,z+.11) for x,y,z in verts]
            key = finishes[mat]
            self.add(key,key,placed,faces)
        p = self.slab
        p('trim',-2.19,-2.07,2.35,4.17,.11,.52)
        p('limestone',-2.7,3.31,.435,9.97,.026,.11)
        p('mat',-1.98,1.32,.45,1.45,.11,.118)
        # Close the full inherited 6.88 m bay. The old opaque aperture hid
        # the unlined returns between the 5.06 m reveal and the angled walls.
        for a,b in ((-3.44,-2.53),(2.53,3.44)):
            p('cladding',a,b,-.026,.184,.001,6.72)
        for a,b in ((-2.53,-2.31),(2.31,2.53)):
            p('cladding',a,b,.01,.192,.001,6.72)
        p('red',-2.82,-2.70,.006,6.43,.11,2.94)
        p('lining',3.31,3.43,.006,6.43,.11,2.94)
        for a,b in ((-2.7,-2.31),(2.31,3.31)):
            p('lining',a,b,0,.19,.11,3.08)
        for a,b in ((-2.7,-1.08),(2.08,3.31)):
            p('lining',a,b,6.402,6.54,.11,2.89)
        for a in (-1.21,2.08):
            p('lining',a,a+.13,6.54,9.98,.11,2.9)
        p('lining',-1.08,2.08,9.91,10.04,.11,2.88)
        for d in (6.18,8.69):
            p('lamp',-.047,.84,d-.07,d+.07,2.854,2.87)
        p('alloy',-.045,.845,9.855,9.904,.11,2.302)
        p('trim',.392,.408,9.85,9.855,.11,2.25)
        p('lining',-2.7,3.31,.08,9.96,2.87,3.083)
        p('red',-2.31,2.31,-.04,.08,2.82,3.083)
        for i in (-1.75,-.13,2.33):
            for d in (1.07,3.05):
                p('lamp',i-.07,i+.07,d-.064,d+.064,2.843,2.87)

    def build(self):
        self.finishes()
        self.finish_material('oak',(.53,.36,.19))
        self.finish_material('red',(.45,.037,.023))
        self.finish_material('cladding',(.331,.332,.318),.51,.25)
        self.finish_material('seat',(.106,.15,.145))
        self.glass_finish('drum_glass',.19)
        self.glass_finish('door_glass',.26)
        self.glazing()
        self.hall()
        # Reconcile the inherited 11 cm sill and 2.4 cm public paving.
        self.fall('limestone',-2.525,2.525,-3.12,-1.315,.026,.11,.012)
        for x,y in ((-2.03,-2.19),(-.12,-2.8),(1.89,-2.15)):
            base = .026 + (y+3.12)*.084/1.805
            self.tube('alloy','alloy',(x,y,base-.005),(x,y,base+.812),.047)
            self.tube('trim','trim',(x,y,base+.812),(x,y,base+.98),.048)
            self.slab('lining',x-.025,x+.025,y-.051,y-.037,base+.86,base+.935)
        return self.place()

    def verify_fit(self):
        assert not bpy.data.objects['PEL318_folded_screen_surround'].hide_render
        assert all(bpy.data.objects[k].hide_render for k in self.archive)
        distance = self.distance
        for x in (-3.39,-2.61,2.61,3.39):
            for z in (1.5,3.8):
                assert abs(distance('cladding',x,-1.,z,self.v)-.974)<.001
        for x in (-1.09,.4,1.65):
            assert abs(distance('limestone',x,-2.33,1,-UP)-.9372)<.002
        for x in (-.9,.4,2.39):
            assert abs(distance('limestone',x,2,1,-UP)-.89)<.001
        assert abs(distance('alloy',.4,1.,1.45,self.v)-8.855)<.001
        assert abs(distance('oak',2.4,.5,.48,self.v)-2.964)<.001
        assert abs(distance('door_glass',.59,-.66,1.4,self.u)-.303)<.001
        assert abs(distance('trim',.4,-.098,1.44,self.u)+distance('trim',.4,-.098,1.44,-self.u)-ENTRY_WIDTH)<.001
        return dict(doorClearWidth=ENTRY_WIDTH,drumRadius=.784,doorLeaves=3,streetPosts=3,
                    thresholdLip=.01,counterHeights=[.75,1.12],liftDistance=10.)


class Clements(Lobby):
    code = 'STC'
    center = (-6.452974,-12.402706)
    axis = (-.96525401,.26131329)
    archive = ('STC336_vestibule_rear',)
    evidence = {
        'data/collections/stc-lane336/lse-lane-20261006.jpg':
        'https://www.lse.ac.uk/all-images/gsos-st-clements-stc-building.x73413360.jpg',
        'data/collections/stc-main-entry294/accessable-main-20230517.jpg':
        'https://phoenixstoragelive.blob.core.windows.net/sectionimages/f01611ec-c306-bb4e-b7d5-98841744f643',
    }
    references = (ACCESS+'st-clement-s#outside-access-main-entrance',)
    limits = ('Main elevation follows the October 2026 LSE image. The planter and door divisions '
              'follow an earlier close view. The depth and fit-out behind the door are indicative.')

    def planter(self):
        p = self.slab
        # Front edge remains inside the jamb, clear of the full sloping strip.
        p('limestone',-1.69,-.14,-.014,.406,.018,.104)
        p('trim',-1.644,-.48,.013,.366,.104,.502)
        p('soil',-1.613,-.511,.041,.339,.502,.516)
        for i in range(13):
            x = -1.571+.083*i
            d = .127+.099*(i%2)+.027*sin(6.7*i)
            for j in range(4):
                a = tau*(j/4+i*.38)
                h = .711+.074*sin(i*4.28+j*1.47)+.047*cos(i*2.311+j)
                key = 'leaf' if (i+j)%3 else 'sage'
                # A closed, tapered leaf with a ridge, offset in the direction of growth.
                ring = [(x+.063*cos(a)+.062*cos(a+t),d+.053*sin(a)+.047*sin(a+t),.12+.57*h)
                        for t in (0.,tau/4,tau/2,3*tau/4)]
                ends = [(x,d,.492), *ring, (x+.127*cos(a),d+.106*sin(a),h)]
                faces = [(0,b,a) for a,b in ((1,2),(2,3),(3,4),(4,1))]
                self.add(key,key,ends,faces+[(5,a,b) for _,b,a in faces])

    def build(self):
        self.finishes()
        self.finish_material('soil',(.052,.026,.016))
        self.finish_material('leaf',(.045,.143,.031))
        self.finish_material('sage',(.177,.276,.085))
        self.finish_material('notice',(.031,.081,.124))
        self.finish_material('recess',(.163,.156,.129))
        self.planter()
        p = self.slab
        p('notice',1.444,1.756,-.299,-.262,1.698,1.987)
        p('lining',1.486,1.716,-.307,-.298,1.779,1.797)
        p('alloy',1.444,1.756,-.294,-.262,1.469,1.687)
        # Return the paved edge into the doorway. Keep the surveyed door and ramp.
        p('mat',.082,1.024,.528,1.802,.129,.139)
        p('lining',-.08,1.217,.534,2.113,2.601,2.667)
        p('lamp',.263,.874,.908,1.061,2.58,2.601)
        p('limestone',-.64,1.911,2.14,4.736,.04,.129)
        p('limestone',-.07,1.226,2.11,2.14,.04,.129)
        p('lining',-.64,1.94,2.11,4.74,2.598,2.687)
        for a,b in ((-.64,-.04),(1.18,1.911)):
            p('lining',a,b,2.11,2.215,.129,2.598)
        for x in (-.69,1.911):
            p('lining',x,x+.073,2.119,4.749,.129,2.598)
            p('trim',x-.009,x+.08,2.189,4.749,.129,.242)
        p('lining',-.64,1.92,4.732,4.82,.129,2.598)
        p('recess',.403,1.396,4.653,4.732,.129,2.29)
        p('trim',.475,1.325,4.64,4.653,.154,2.219)
        p('recess',.492,1.305,4.625,4.64,.162,2.203)
        p('notice',.564,.766,4.619,4.625,1.017,1.984)
        p('alloy',1.058,1.233,4.589,4.626,1.102,1.138)
        p('lamp',-.124,1.404,3.409,3.593,2.576,2.598)
        return self.place()

    def verify_fit(self):
        lane = StreetFace(1)
        assert (self.origin-lane.world(5.44,0,0)).length < .001
        assert abs(self.distance('mat',.52,1.,1,-UP)-.861)<.001
        assert abs(self.distance('limestone',-.81,.08,1,-UP)-.896)<.001
        assert abs(self.distance('notice',.64,.21,1.42,self.v)-4.409)<.001
        for k in ('clear_upper_panes','smoke_lower_panes','unequal_door_leaves',
                  'sloping_main_approach','main_leaf_pull'):
            assert not bpy.data.objects['STC336_'+k].hide_render
        return dict(doorClearWidth=.90, retainedRampWidth=1.38, planterToRampClearance=.34,
                    innerReturn=4.732)


class Lewis(Lobby):
    code = 'SAL'
    center = (95.1958313,110.0391693)
    axis = (-.911043823,-.412309557)
    public_study = 'SAL_PUBLIC_INTERIOR222'
    archive = ('SAL221_reception_oak','SAL221_access_gate_steel','SAL221_counter_and_readers')
    evidence = {
        **{item['local_file']:item['url'] for item in
           read(ROOT/'data/collections/sal-structure221/sources.json')['sources'] if item.get('local_file','').endswith('.jpg')},
        **{'data/collections/sal-exterior-2026/'+item['file']:item['url'] for item in
           read(ROOT/'data/collections/sal-exterior-2026/sources.json')['photos']},
    }
    references = (ACCESS+'sir-arthur-lewis-building',)
    limits = ('June 2026 survey sets the desk height and bypass. Joinery and roof follow earlier '
              'project images. Gate positions, side lining and paving dimensions are estimated. '
              'Temporary scaffolding and the unlocated second door are omitted.')

    def access(self):
        # Glass leaves in the three standard lanes and on the surveyed bypass.
        p = self.slab
        for x in (-.10,.61,1.32,2.03):
            for y in (-.72,.02):
                self.tube('alloy','alloy',(x,y,.10),(x,y,1.07),.105)
            p('alloy',x-.105,x+.105,-.72,.02,.10,1.07)
            p('trim',x-.073,x+.073,-.757,-.561,1.07,1.099)
            p('indicator',x-.046,x+.046,-.729,-.7,1.099,1.105)
        for x in (-.10,.61,1.32):
            for a,b in ((x+.105,x+.34),(x+.37,x+.605)):
                p('gate_glass',a,b,-.402,-.383,.278,.984)
                p('alloy',a,b,-.412,-.373,.966,.989)
        for x in (-1.358,-.306):
            p('alloy',x-.046,x+.046,-.448,-.343,.10,1.036)
        p('gate_glass',-1.301,-.363,-.405,-.389,.167,.991)
        p('alloy',-1.31,-.356,-.421,-.371,.976,1.013)
        p('gate_glass',-2.278,-1.404,-.405,-.389,.167,.991)
        p('alloy',-2.278,-1.404,-.421,-.371,.976,1.013)

    def reception(self):
        p = self.slab
        # A 1.01 m worktop above the retained 0.10 m floor.
        p('oak',.1,2.04,1.15,1.99,.27,1.023)
        p('oak',.1,2.04,1.15,1.34,1.023,1.074)
        p('counter',.07,2.07,1.119,1.368,1.074,1.11)
        p('counter',.143,2.,1.37,1.943,1.023,1.044)
        for i in range(1,8):
            x = .1 + i*.2425
            p('reveal',x-.004,x+.004,1.145,1.15,.275,1.072)
        p('trim',.83,1.054,1.43,1.604,1.045,1.062)
        p('trim',.915,.968,1.503,1.562,1.062,1.229)
        p('trim',.684,1.199,1.47,1.526,1.192,1.506)
        p('alloy',.717,1.163,1.459,1.472,1.218,1.478)
        # Continue the soffit lighting along the clear path, leaving all the
        # documented openings on the opposite side intact.
        for x in (-2.22,2.22):
            p('lining',x-.089,x+.089,-2.645,20.31,2.816,3.011)
            p('lamp',x-.019,x+.019,-2.559,20.218,2.80,2.816)
        p('lining',2.161,2.224,-2.69,20.306,.1,2.816)
        p('limestone',2.149,2.161,-2.69,20.306,.1,.224)
        for i in range(1,15):
            y = -2.64+1.51*i
            p('limestone',2.157,2.161,y,y+.012,.224,2.812)
        p('mat',-2.136,2.046,-2.695,-1.464,.10,.114)
        p('mat',-2.24,-1.1,8.448,9.772,.1,.114)
        p('mat',-2.24,-1.1,14.958,16.228,.1,.114)

    def approach(self):
        p = self.slab
        # Meet the metal threshold without a gap above the site surface.
        self.fall('limestone',-2.55,2.4,-6.21,-2.872,.026,.099,-.073)
        # The permanent wall and coping in the forecourt photo, without
        # its temporary scaffold. Keep the existing boundary pier to the left.
        p('brick',2.391,2.676,-6.18,-2.649,-.062,1.755)
        p('limestone',2.368,2.706,-6.207,-2.61,1.755,1.848)
        p('limestone',2.364,2.706,-6.191,-2.647,-.06,.242)
        p('trim',2.35,2.391,-5.256,-4.438,1.197,1.506)
        for h in (1.312,1.399):
            p('frit',2.345,2.35,-5.164,-4.539,h,h+.013)
        for i in range(18):
            x = -2.21+.26*i
            p('alloy',x,x+.018,-3.125,-2.87,.085,.101)
        p('mat',-2.27,2.295,-3.126,-2.871,.089,.097)
        for a,b in ((-2.32,-1.59),(-1.38,-.74),(-.60,.05),(.37,1.28),(1.51,2.31)):
            for z in (1.069,1.571):
                p('frit',a,b,-2.83,-2.826,z,z+.028)

    def build(self):
        self.finishes()
        self.finish_material('oak',(.497,.29,.114),.49)
        self.finish_material('reveal',(.236,.123,.043))
        self.finish_material('counter',(.311,.285,.227),.38)
        self.finish_material('indicator',(.056,.491,.217),light=.85)
        self.finish_material('frit',(.62,.61,.56))
        self.finish_material('brick',(.304,.103,.055),.85)
        self.glass_finish('gate_glass',.31)
        self.access()
        self.reception()
        self.approach()
        return self.place()

    def verify_fit(self):
        origin,axis,_,_ = registration()
        assert (self.origin-origin).length<.001 and (self.u-axis).length<.001
        assert abs(self.distance('counter',1.57,1.22,1.85,-UP)-.74)<.001
        for y in (-.421,-.38):
            width = sum(self.distance('alloy',-.79,y,.65,sign*self.u) for sign in (-1,1))
            assert abs(width-.96)<.001
        for x in (-1.8,-.25,1.62):
            assert abs(self.distance('limestone',x,-2.88,1,-UP)-.901)<.001
        return dict(counterHeight=1.01,bypassWidth=.96,gateLanes=3,retainedEntryWidths=[1.60,1.10])


BLENDER = ROOT/'result/blender'
PREVIOUS = BLENDER/'v364-verified'
OUTPUT = BLENDER/'v365-verified'
EDITION = EntranceEdition(
    365, PREVIOUS/'LSE_campus_detailed_v364.blend',
    'f046cf2742003589bc1a2647516b41bd654f539f699be9d2c068586e3d56bf75',
    PREVIOUS/'stage364', OUTPUT/'LSE_campus_detailed_v365.blend', OUTPUT/'stage365',
    'Pethick-Lawrence reception, St Clement’s Lane threshold and Sir Arthur Lewis glass pavilion',
    (Pethick,Clements,Lewis),
)


if __name__ == '__main__':
    build(EDITION)

"""Rebuild the visible threshold at 20 Kingsway and two Aldwych corner openings.

Dimensions are in metres in the inherited frontage of each building. Viewed
from the street, local x runs right, depth runs inwards and z runs up.
"""
import sys
from math import cos, radians, sin
from pathlib import Path

import bmesh
import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from refine_campus_entrances363 import EntranceEdition, Frontage, UP, build, verify


class GlazedFrontage(Frontage):
    def glass_finish(self, key, opacity):
        # Set physical transmission separately from the browser's single
        # alpha layer. The panes have two interfaces in the path tracer.
        self.finish_material(key, (.795,.854,.873), .043)
        mat = self.materials[key]
        mat.node_tree.nodes['Principled BSDF'].inputs['Transmission Weight'].default_value = .993
        mat['webOpacity'], mat['webClosedGlazing'] = opacity, True
        return mat

    def reglaze(self, name, opacity):
        source = bpy.data.objects[self.archive[0]]
        assert all(p.material_index < len(source.data.materials) and
                   source.data.materials[p.material_index].get('webClosedGlazing')
                   for p in source.data.polygons)
        obj = source.copy()
        obj.data = source.data.copy()
        obj.name = obj.data.name = self.prefix + name
        self.collection.objects.link(obj)
        obj.data.materials.clear()
        obj.data.materials.append(self.glass_finish(name, opacity))
        for face in obj.data.polygons:
            face.material_index = 0
        obj.visible_shadow = False
        return obj

    def verify_glass(self, key):
        source = bpy.data.objects[self.archive[0]]
        pane = bpy.data.objects[self.prefix+key]
        assert source.hide_render and not pane.hide_render
        assert source.matrix_world == pane.matrix_world
        assert [v.co[:] for v in source.data.vertices] == [v.co[:] for v in pane.data.vertices]
        assert [f.vertices[:] for f in source.data.polygons] == [f.vertices[:] for f in pane.data.polygons]
        assert pane.data.materials[0]['webClosedGlazing']
        return len(pane.data.loop_triangles)


class Kingsway(GlazedFrontage):
    code = 'KSW'
    center = (-78.582413, -55.812019)
    axis = (.409016, -.912527)
    upper = {
        'KSW_D3_recess_shadow_liners': ('upper_liners', 16),
        'KSW219_neutral_reflective_glazing': ('upper_glass', 32),
    }
    archive = (
        'KSW_D3_identity_letters', 'KSW_D3_street_name',
        'KSW_D3_small_LSE_identity', 'KSW_D3_blue_entrance_lamp_support',
        'KSW_NEXT_EXTERIOR195_KSW_D3_blue_entrance_lamp_shade',
        *upper, 'KSW_D3_door_deep_recess', 'KSW_D3_door_pull_handles',
        'KSW_NEXT_EXTERIOR195_KSW_D3_timber_door_leaves',
        'KSW_NEXT_EXTERIOR195_KSW_D3_raised_door_panels',
        'KSW_NEXT_EXTERIOR195_KSW_D3_door_panel_stiles',
    )
    guide = 'https://www.accessable.co.uk/london-school-of-economics/access-guides/20-kingsway'
    evidence = {
        'data/collections/cowdray333/property-handbook-2026.pdf':
            'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf#page=25',
        'data/建筑图片/KSW_20 Kingsway/01_建筑实拍/exteriors_lse_estate_009.jpg':
            'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate',
        'result/blender/ksw260/accessable-main-01.jpg': guide,
        'result/blender/ksw260/accessable-main-02.jpg': guide,
        'result/blender/ksw260/accessable-main-03.jpg': guide,
    }
    references = []
    limits = ('The estate and approach photographs show the left bracket and an open door. The two steps retain '
              'their existing registration. Panel proportions, leaf angle, blinds, lighting and '
              'the extent of the shallow entrance bay are estimates. No access or routing claim.')

    def keep_upper_windows(self):
        copies = []
        for name, (role, expected) in self.upper.items():
            source = bpy.data.objects[name]
            obj = source.copy()
            obj.data = source.data.copy()
            obj.name = obj.data.name = self.prefix + role
            self.collection.objects.link(obj)
            bm = bmesh.new()
            try:
                bm.from_mesh(obj.data)
                lower = [v for v in bm.verts if (obj.matrix_world @ v.co).z < 5]
                assert len(lower) == expected
                bmesh.ops.delete(bm, geom=lower, context='VERTS')
                bm.to_mesh(obj.data)
            finally:
                bm.free()
            obj.data.update()
            copies.append(obj)
        return copies

    @staticmethod
    def upper_faces(obj):
        """Include face winding, material, UV coordinates and world position."""
        mesh = obj.data
        uv = mesh.uv_layers.active
        result = []
        for face in mesh.polygons:
            pts = [obj.matrix_world @ mesh.vertices[i].co for i in face.vertices]
            if max(p.z for p in pts) < 5:
                continue
            assert min(p.z for p in pts) > 5
            ring = tuple((tuple(p), tuple(uv.data[i].uv) if uv else ())
                         for p, i in zip(pts, face.loop_indices))
            result.append((mesh.materials[face.material_index].name,
                           min(ring[i:]+ring[:i] for i in range(len(ring)))))
        return sorted(result)

    def portal(self):
        # Shift the two editable inscriptions without mirroring their text.
        # Both surveyed views put the bracket on the viewer's left.
        labels = []
        for source, role, dx, dz in (
                ('KSW_D3_identity_letters', 'letters', -1.69, -.007),
                ('KSW_D3_street_name', 'address', .105, .054)):
            obj = bpy.data.objects[source].copy()
            obj.data = obj.data.copy()
            obj.name = obj.data.name = self.prefix + role
            obj.location += self.u*dx + UP*dz
            self.collection.objects.link(obj)
            labels.append(obj)
        self.materials['badge'] = bpy.data.materials['KSW_D3_LSE_red']
        self.materials['blue'] = bpy.data.materials['KSW_D3_entrance_blue_light_bracket']
        self.materials['base'] = bpy.data.objects['KSW260_recessed_two_step_approach'].data.materials[0]
        p = self.panel
        for x in (-1.14,1.14):
            p('base',x-.36,x+.36,-.395,.19,-.05,.17)
        p('base',-1.55,1.55,-.571,-.295,3.983,4.26)
        p('badge',-.807,-.573,-.595,-.569,4.004,4.238)
        p('blue',-1.529,-1.391,-.477,-.341,3.354,3.792)
        self.tube('blue','blue',self.point(-1.46,-.512,3.36),self.point(-1.46,-.696,4.38),.037)
        for z in (3.406,3.685):
            p('blue',-1.49,-1.43,-.606,-.446,z,z+.046)
        for side in (-1,1):
            self.tube('blue','blue',self.point(-1.46,-.69,4.33),
                      self.point(-1.46+.296*side,-.78,4.83),.025)
        p('blue',-1.821,-1.099,-.89,-.668,4.82,4.884)
        p('enamel',-1.78,-1.14,-.86,-.691,4.78,4.82)
        p('shadow',.969,1.347,-.732,-.564,4.043,4.215)
        p('enamel',.995,1.321,-.738,-.732,4.073,4.185)
        return labels

    def door(self, right):
        # Both leaves retain the same four panels. Rotate around the jamb,
        # including the hardware, rather than omitting the open leaf.
        turn = radians(78) if right else 0.
        hinge = self.point(.73 if right else -.73, .063, 0)
        along = cos(turn)*self.u - sin(turn)*self.v
        inward = sin(turn)*self.u + cos(turn)*self.v
        sign = -1 if right else 1

        def rail(key, a, b, front, back, bottom, top):
            center = hinge + along*(sign*(a+b)/2) + inward*((front+back)/2) + UP*((bottom+top)/2)
            self.box(key, key, center, (b-a, back-front, top-bottom), self.angle-turn)

        rail('oak', 0, .727, -.018, .038, .251, 3.275)
        for z0, z1 in ((.355,.97), (1.08,1.46), (1.61,2.43), (2.55,3.17)):
            # Stepped mouldings leave a dark line around the raised panel.
            rail('field', .134,.593, -.039,-.018, z0+.036,z1-.036)
            for a in (.097,.602):
                rail('bead', a,a+.028, -.057,-.018, z0,z1)
            for h in (z0,z1-.028):
                rail('bead', .125,.602, -.057,-.018, h,h+.028)
        rail('bronze', .617,.672, -.046,-.018, 1.28,1.53)
        rail('bronze', .518,.653, -.094,-.046, 1.321,1.35)
        if not right:
            self.tube('disc','disc',self.point(-.366,.008,2.02),self.point(-.366,.024,2.02),.12)
            self.panel('enamel',-.413,-.319,.002,.008,2.012,2.033)

    def build(self):
        retained = self.keep_upper_windows()
        self.finish_material('oak', (.092,.028,.014), .41)
        self.finish_material('field', (.128,.043,.019), .38)
        self.finish_material('bead', (.187,.071,.032), .34)
        self.finish_material('bronze', (.41,.24,.087), .36, .65)
        self.finish_material('reveal', (.49,.448,.367))
        self.finish_material('shadow', (.064,.069,.066))
        self.finish_material('disc', (.017,.123,.293))
        self.finish_material('enamel', (.86,.84,.72))
        self.finish_material('blind', (.23,.291,.31))
        self.finish_material('lamp', (1.,.82,.55), light=2.35)
        self.glass_finish('glass', .29)
        labels = self.portal()
        self.door(False)
        self.door(True)
        p = self.panel
        for x in (-.82,.73):
            p('oak',x,x+.09, .033,.174, .245,3.28)
        p('oak',-.82,.82, .032,.174, 3.28,3.49)
        p('shadow',-.82,.82, .165,2.32, .18,.245)
        p('reveal',-.82,.82, .17,2.32, 3.28,3.34)
        for x in (-.82,.744):
            p('reveal',x,x+.076, .174,2.34, .245,3.28)
        p('reveal',-.744,.744, 2.30,2.38, .245,3.28)
        p('shadow',-.65,.65, 2.25,2.30, .245,2.56)
        p('reveal',-.612,.612, 2.228,2.25, .245,2.515)
        p('bronze',.275,.318, 2.18,2.23, 1.18,1.43)
        p('lamp',-.55,.55, 1.13,1.64, 3.246,3.28)
        # Plaque on the right pier and a bell at the left jamb.
        p('shadow',.932,1.346, -.39,-.342, 1.79,2.045)
        p('enamel',1.045,1.276, -.394,-.39, 1.923,1.945)
        p('bronze',-.81,-.738, -.012,.034, 1.065,1.235)
        for x in (-3.11735,3.11735):
            for a,b in ((1.135,3.676),(4.1116,4.765)):
                p('glass',x-1.33948,x+1.33948,.199,.217,a,b)
            # A shallow return behind each window stops the transparent
            # shopfronts looking through to the far side of the block.
            p('shadow',x-1.39,x+1.39,1.37,1.43,1.075,4.8)
            for edge in (x-1.39,x+1.34):
                p('reveal',edge,edge+.05,.225,1.37,1.075,4.8)
            p('reveal',x-1.34,x+1.34,.227,1.37,1.072,1.135)
            p('reveal',x-1.34,x+1.34,.227,1.37,4.75,4.81)
            p('lamp',x-.845,x+.845,.76,.91,4.70,4.75)
            if x < 0:
                p('blind',x-1.33,x+1.33,.429,.452,1.31,3.715)
                p('enamel',x-1.33,x+1.33,.416,.437,1.292,1.322)
            else:
                p('oak',x-1.34,x+1.34,.86,1.28,1.135,1.51)
                p('reveal',x-1.34,x+1.34,.815,1.325,1.51,1.565)
                for u in (x-.91,x+.91):
                    p('reveal',u-.07,u+.07,1.24,1.37,1.565,4.75)
        parts = self.finish()
        bpy.data.objects[self.prefix+'glass'].visible_shadow = False
        return retained + labels + parts

    def verify_fit(self):
        assert all(bpy.data.objects[n].hide_render for n in self.archive)
        assert not bpy.data.objects['KSW260_recessed_two_step_approach'].hide_render
        from refine_campus_entrances363 import triangles
        retained = sum(triangles(bpy.data.objects[self.prefix+k]) for k in ('letters','address'))
        assert abs(self.distance('badge',-.794,-1,4.13,self.v)-.405)<.001
        assert abs(self.distance('base',1.255,-1,.123,self.v)-.605)<.001
        for source, (key, _) in self.upper.items():
            copy = bpy.data.objects[self.prefix+key]
            assert self.upper_faces(copy) == self.upper_faces(bpy.data.objects[source])
            assert all((copy.matrix_world@v.co).z > 5 for v in copy.data.vertices)
            retained += len(copy.data.loop_triangles)
        for x in (-3.12,3.12):
            for z in (1.83,4.24):
                assert abs(self.distance('glass',x,-.5,z,self.v)-.699)<.001
        assert abs(self.distance('field',-.38,-1,1.87,self.v)-1.024)<.001
        assert abs(self.distance('reveal',.39,.20,1.67,self.v)-2.028)<.001
        return dict(retainedTriangles=retained,upperWindowFacesUnchanged=True,
                    doorOpening=1.46,openLeafDegrees=78,approachSteps=2,backedPanes=4)


class Aldwych(GlazedFrontage):
    public_study = '61A_PUBLIC_STRUCTURE222_study'
    archive = ('ALD302_entry_glazing',)
    code = '61A'
    center = (-40.832898, -129.292874)
    axis = (.918904, -.394482)
    evidence = {
        'data/collections/aldwych-frontage302/61-aldwych-lse-existing.jpg':
            'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Images/LSE-Estate/61Aldwych-1.jpg',
        'data/collections/aldwych-boundary243/existing_aldwych_elevation.pdf':
            'https://idoxpa.westminster.gov.uk/online-applications/files/965F73D68C9A10DD01975C41CA49872D/pdf/25_06721_ADV-EXISTING_ALDWYCH_ELEVATION-8778916.pdf',
        'data/documents/61aldwych_brochure_2021.pdf':
            'https://s3-eu-west-1.amazonaws.com/agents-society-assets-files/ae303325518c4f9634961cdca4a7cfdc-61%20Aldwych_A4%20Brochure_2021_.pdf',
    }
    references = []
    limits = ('The 2025 existing elevation fixes the glazing pattern. The 2021 brochure supports '
              'a walnut seating bay, a pale reception counter and stone panels. Visible placement '
              'is compressed into the existing recess. The separate historic reception study and '
              'the provisional 61A to Connaught boundary are unchanged.')

    def build(self):
        self.materials['bronze'] = bpy.data.materials['ALD302_dark_bronze_joinery']
        self.finish_material('travertine', (.68,.65,.57), .38)
        self.finish_material('walnut', (.143,.066,.032), .47)
        self.finish_material('upholstery', (.061,.074,.078))
        self.finish_material('alloy', (.34,.31,.233), .38,.56)
        self.finish_material('lamp', (1.,.855,.66), light=2.45)
        self.finish_material('joints', (.17,.151,.125))
        p = self.panel
        # Preserve the seven original panes, both numbered plates and bronze
        # transom. The pulls and shoes sit on the two central leaves only.
        for x in (-.14,.14):
            p('alloy',x-.018,x+.018,.156,.192,.86,1.58)
            for z in (.88,1.56):
                p('alloy',x-.018,x+.018,.192,.267,z-.015,z+.015)
        for x in (-.68,.68):
            p('bronze',x-.647,x+.647,.23,.29,.108,.165)
        p('upholstery',-1.29,1.29,.298,1.136,.036,.048)
        p('joints',-2.72,2.72,2.06,2.10,.036,3.70)
        for i in range(8):
            x = -2.72+i*.68
            p('travertine',x+.008,x+.672,2.0,2.06,2.42,3.699)
            p('walnut' if i<3 else 'travertine',x+.007,x+.673,2.008,2.06,.04,2.401)
        p('walnut',-2.724,-2.65,.326,2.00,.04,2.4)
        p('travertine',-.80,-.57,1.38,2.00,.036,3.695)
        # Reception desk and recessed dark toe, leaving the centre path open.
        p('walnut',1.18,2.63,1.46,1.98,.036,.176)
        p('travertine',1.12,2.70,1.39,1.98,.176,1.011)
        p('walnut',1.095,2.714,1.37,1.995,1.011,1.052)
        p('upholstery',1.991,2.043,1.766,1.83,1.052,1.265)
        p('upholstery',1.791,2.243,1.763,1.828,1.26,1.547)
        for x in (-2.25,-1.405):
            p('upholstery',x-.31,x+.31,1.234,1.849,.38,.507)
            p('upholstery',x-.31,x+.31,1.766,1.891,.507,.925)
            for a in (x-.27,x+.27):
                for d in (1.28,1.801):
                    p('walnut',a-.021,a+.021,d-.021,d+.021,.036,.38)
                p('walnut',a-.027,a+.027,1.32,1.766,.652,.70)
                p('walnut',a-.019,a+.019,1.32,1.358,.507,.652)
        for x in (-2.19,-1.12,0,1.12,2.19):
            self.tube('lamp','lamp',self.point(x,1.06,3.666),self.point(x,1.06,3.698),.065)
        p('lamp',.92,2.68,1.979,2.034,2.401,2.42)
        return [self.reglaze('ALD302_clear_neutral_glazing', .23)] + self.finish()

    def verify_fit(self):
        for part in ('address_plaque_letters','door_and_upper_light_frames'):
            assert not bpy.data.objects['ALD302_'+part].hide_render
        assert abs(self.distance('travertine',1.7,.31,.76,self.v)-1.08)<.001
        assert abs(self.distance('walnut',-1.2,.31,1.43,self.v)-1.698)<.001
        assert abs(self.distance('upholstery',.14,1,1,-UP)-.952)<.001
        return dict(retainedTriangles=self.verify_glass('ALD302_clear_neutral_glazing'),
                    originalGlassLights=7,retainedRecess=2.10,doorPulls=2,visibleChairs=2)


class Garrick(GlazedFrontage):
    archive = ('COL195_FINISH_GLASS181_COL_V99_corner_D4_recessed_glass',)
    code = 'COL'
    center = (6.938534, -126.322443)
    axis = (.767972, -.640484)
    evidence = {
        'data/建筑图片/COL_Columbia House/01_建筑实拍/exteriors_lse_estate_004.jpg':
            'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate',
        'data/建筑图片/COL_Columbia House/01_建筑实拍/campus_photos_round2_COL_food_outlets_11.png':
            'https://campuslife-browzer-platform.s3.eu-west-2.amazonaws.com/images/690adc6e830f75a004b39ad1f4f19679',
    }
    references = ['https://food.lse.ac.uk/outlets']
    limits = ('The estate photograph locates the dark framed corner entrance. The ground-floor '
              'food directory photograph supports the timber seating, brick, ceiling services and '
              'lights. Their position in the view is estimated. No link to the lower-ground restaurant '
              'or surveyed ground-floor layout is implied.')

    def build(self):
        self.finish_material('soffit', (.154,.146,.123))
        self.finish_material('floor', (.172,.155,.136))
        self.finish_material('stone', (.55,.50,.41))
        self.finish_material('brick', (.314,.134,.072))
        self.finish_material('oak', (.474,.259,.105), .46)
        self.finish_material('steel', (.083,.083,.073), .46,.43)
        self.finish_material('lamp', (1.,.775,.49),light=3)
        p = self.panel
        # The approach remains free between the outboard seating bays. The
        # street view ends at the stepped back wall, below the first floor.
        p('stone',-.91,.91,-.028,.35,.012,.063)
        p('floor',-.94,.94,.35,1.19,.006,.063)
        p('floor',-1.78,1.78,1.19,3.84,.006,.063)
        p('soffit',-1.78,1.78,.426,3.84,3.729,3.80)
        p('soffit',-1.78,1.78,3.77,3.865,.063,3.73)
        for s in (-1,1):
            a,b = sorted((s*.942,s*1.02))
            p('stone',a,b,.424,1.205,.063,3.729)
            a,b = sorted((s*.942,s*1.78))
            p('brick',a,b,1.19,1.27,.063,3.729)
            a,b = sorted((s*1.69,s*1.78))
            p('brick',a,b,1.27,3.77,.063,3.729)
            x=1.273*s
            p('steel',x-.15,x+.15,2.245,2.56,.063,.102)
            p('steel',x-.036,x+.036,2.38,2.438,.102,.795)
            p('oak',x-.335,x+.335,2.081,2.741,.795,.844)
            for z in (1.813,3.064):
                p('oak',x-.235,x+.235,z-.213,z+.213,.478,.531)
                d=z+(.18 if z>2 else -.18)
                p('oak',x-.232,x+.232,d-.026,d+.026,.531,.964)
                for u in (x-.19,x+.19):
                    for v in (z-.171,z+.171):
                        p('steel',u-.015,u+.015,v-.015,v+.015,.063,.478)
            p('steel',x-.018,x+.018,2.375,2.41,2.08,3.729)
            p('lamp',x-.164,x+.164,2.342,2.49,1.979,2.08)
        for x in (-.48,.48):
            self.tube('stone','stone',self.point(x,.61,3.47),self.point(x,3.77,3.47),.082)
        for d in (1.08,2.82):
            p('steel',-.77,.77,d-.054,d+.054,3.244,3.34)
            p('lamp',-.736,.736,d-.039,d+.039,3.205,3.244)
            for x in (-.69,.69):
                p('steel',x-.011,x+.011,d-.014,d+.014,3.34,3.729)
        p('brick',-.91,.91,3.68,3.77,.063,2.73)
        for x in (-.48,0,.48):
            p('oak',x-.191,x+.191,3.633,3.68,1.35,2.17)
            p('soffit',x-.164,x+.164,3.611,3.633,1.385,2.135)
        return [self.reglaze('garrick_glass', .28)] + self.finish()

    def verify_fit(self):
        assert not bpy.data.objects['COL_V99_pull_handles'].hide_render
        for x in (-.64,.64):
            assert abs(self.distance('floor',x,.73,1,-UP)-.937)<.001
            assert abs(self.distance('brick',x,.5,1.1,self.v)-3.18)<.001
        return dict(retainedTriangles=self.verify_glass('garrick_glass'),
                    entranceDepth=3.77,centreClearOfFurniture=1.876,visibleTables=2)


BLENDER = ROOT/'result/blender'
PREVIOUS = BLENDER/'v363-verified'
OUTPUT = BLENDER/'v364-verified'
EDITION = EntranceEdition(
    364, PREVIOUS/'LSE_campus_detailed_v363.blend',
    'c79ac0557ab86b16b4743037c780d95bc2932d91008d020a3528ee232f09f993',
    PREVIOUS/'stage363', OUTPUT/'LSE_campus_detailed_v364.blend', OUTPUT/'stage364',
    '20 Kingsway main entrance and street glazing, 61 Aldwych reception and Garrick corner cafe',
    (Kingsway, Aldwych, Garrick),
)


if __name__ == '__main__':
    build(EDITION)

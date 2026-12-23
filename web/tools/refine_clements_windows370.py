"""Clement's Inn. Restore the depth behind the folded window ribbons of both towers.

The shallow lining only accounts for what is visible from outside. The room
studies have their own geometry and are never inferred from a street photograph.
"""
import hashlib
from pathlib import Path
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
PREVIOUS, OUTPUT = BASE/'v369-verified', BASE/'v370-verified'
HANDBOOK_URL = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
ESTATE = 'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/LSE-Estate'
EVIDENCE = {
    'data/建筑图片/FAW_Fawcett House/01_建筑实拍/exteriors_lse_estate_007.jpg': ESTATE,
    'data/collections/pankhurst-exterior307/pankhurst-estate-handbook-p33.jpg':
        'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/Property-and-Space/LSE-Property-Handbook.pdf#page=33',
}


def office_finish():
    """Two banks of glass-side offices, a row of blinds and the ceiling/sill returns.

    The cloth is painted in strips to keep individual slats out of the depth
    buffer. The returned reveals and the nearer blinds still have parallax.
    """
    canvas = Canvas(512, 256, '374647')
    paint = canvas.rect

    def slats(x, y, w, h, tone, pitch):
        paint(x, y, w, h, tone)
        for at in range(x, x+w, pitch):
            paint(at, y, 1, h, '303c3c', .34)
            if at+1 < x+w:
                paint(at+1, y, 1, h, 'feffea', .19)
        paint(x, y, w, 3, '293330', .33)
        paint(x, y+h-6, w, 6, '232823', .27)

    for bank in range(2):
        y = 80*bank
        for col,tone in enumerate(('516364','455956','635e54','465d60',
                                   '546867','394543','51595c','495650')):
            x = col*64
            phase = (col + 3*bank) % 8
            paint(x, y, 64, 80, tone)
            paint(x+3, y+7, 39, 54, '1a2426', .34)
            paint(x+43, y+7, 19, 54, 'e2e5dc', .13)
            paint(x, y+59, 64, 21, '9b988c', .38)
            paint(x, y+65, 64, 1, '484b48', .65)
            if phase in (1, 4, 7):
                paint(x+12, y+62, 29, 3, 'fff9d9')
                paint(x+14, y+60, 25, 2, 'eedebf', .35)
            if phase in (3, 4, 6):
                paint(x+9, y+9, 45, 2, 'bea484')
                paint(x+22, y+11, 2, 6, '25272b')
                paint(x+16, y+15, 15, 10, '212728')
            if phase in (0, 2, 3, 7):
                w = (24, 12, 45, 10)[phase % 4]
                slats(x + (64-w if bank else 0), y, w, 80, 'a3aba3', 3)
            paint(x, y, 2, 80, '303b3c')
            for j in range(11):
                paint(x, y+j, 64, 1, '172422', .48-.04*j)
                paint(x, y+79-j, 64, 1, '111b1b', .58-.05*j)

    for i, tone in enumerate(('909e98','bac0b2','d1c9ae','677a74','c0c4bd','92a3a1','6b807d','b7afa0')):
        slats(i*64, 160, 64, 56, tone, 4)
    paint(0, 216, 512, 27, '837e74')
    for x in range(0,512,32):
        paint(x, 216, 1, 27, '4f5350')
    for x in (16, 146, 341, 432):
        paint(x, 223, 25, 10, '484d49')
        paint(x+1, 224, 23, 8, 'fff9d6')
    for i in range(13):
        paint(0, 243+i, 512, 1, 'b0a796', .05*i)
    return canvas.png()


def courses(code):
    """Derive each opening from its own precast panel, including the two narrow returns."""
    obj = bpy.data.objects[code+'_D3_aggregate_spandrels']
    matrix = obj.matrix_world
    normals = matrix.to_3x3().inverted().transposed()
    for start in range(0, len(obj.data.polygons), 6):
        # Opposing faces winding along the surveyed clockwise footprint.
        face = obj.data.polygons[start+3]
        n = (normals@face.normal).normalized()
        u = UP.cross(n)
        center = matrix@face.center
        w = 2*max((matrix@obj.data.vertices[k].co-center).dot(u) for k in face.vertices)
        assert w > 2.6 and abs(n.z)<1e-5, (obj.name,start,w,n)
        level = round((center.z - 5.01)/3.3)
        assert 0<=level<12 and abs(center.z - 5.01 - 3.3*level)<.001
        yield center+1.645*UP, u, n, w, level


class Tower(Storefront):
    evidence = EVIDENCE
    references = [HANDBOOK_URL+'#page=22', HANDBOOK_URL+'#page=33']
    limits = ('Opening positions, corner folds and storey heights follow the campus model. '
              'Aggregate, tint, curtain positions and lining depth are photographic estimates. '
              'The views behind the windows do not survey or replace any room.')

    def finishes(self):
        self.glass_finish('ribbon_glass', .355)
        glass = self.materials['ribbon_glass']
        glass.diffuse_color = (.549,.784,.778,1)
        glass.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = glass.diffuse_color
        self.finish_material('aggregate_concrete', (.485,.449,.393), .81)
        stone = self.materials['aggregate_concrete']
        tree = stone.node_tree
        noise = tree.nodes.new('ShaderNodeTexNoise')
        noise.inputs['Scale'].default_value = 44.
        position = tree.nodes.new('ShaderNodeNewGeometry')
        ramp = tree.nodes.new('ShaderNodeValToRGB')
        for e,c in zip(ramp.color_ramp.elements, ((.365,.336,.301,1),(.605,.562,.485,1))):
            e.color = c
        bump = tree.nodes.new('ShaderNodeBump')
        bump.inputs['Distance'].default_value = .002
        bump.inputs['Strength'].default_value = .29
        surface = tree.nodes['Principled BSDF']
        for src, dst in ((position.outputs['Position'],noise.inputs['Vector']),
                         (noise.outputs['Fac'],ramp.inputs['Fac']),
                         (ramp.outputs['Color'],surface.inputs['Base Color']),
                         (noise.outputs['Fac'],bump.inputs['Height']),
                         (bump.outputs['Normal'],surface.inputs['Normal'])):
            tree.links.new(src,dst)
        # A single packed sRGB atlas and one opaque primitive per tower.
        self.painted('lining', office_finish(), 'Clement’s Inn, estimated view through office glazing')

    def bays(self):
        vertices, faces, regions = [], [], []

        def quad(corners, region):
            first = len(vertices)
            vertices.extend(corners)
            faces.append(tuple(range(first,first+4)))
            regions.append(region)

        for i,(center,u,n,width,level) in enumerate(courses(self.code)):
            left = (width-.44)/2
            inset = left-.39
            rear = .92
            def point(x,y,h):
                return center+x*u-y*n+h*UP
            def ring(radius,y):
                return [point(side*radius,y,z) for side,z in ((-1,-1),(1,-1),(1,1),(-1,1))]
            front, back = ring(left,.279), ring(inset,rear)
            offset = (i*47+level*73)%512
            right = offset + round(2*inset*35)
            base = 80*((i//12+level)%2)
            quad(back,(offset,right,base+3,base+77))
            for j in range(4):
                k = (j+1)%4
                corners = (front[j],front[k],back[k],back[j])
                if j==2:
                    region = (offset,right,219,240)
                else:
                    region = (4,38,253,245)
                quad(corners,region)
            # Folded corners leave a narrow margin at each end. The forward
            # layer stops short of both walls even on the smallest return.
            for leaf in range(1+int(left>4.9)):
                skin = (i*5 + level*2 + leaf*5 + self.shift)%8
                w = min(left-.19, .59+.18*(skin%5))
                shift = min(.38, .09*skin)
                lo = -left+.13+shift if (i+level//2+leaf)%2 else left-.13-w-shift
                x = 64*skin
                quad([point(a,.378,h) for a,h in
                      ((lo,-.973),(lo+w,-.973),(lo+w,.974),(lo,.974))],
                     (x+2,x+min(62,2+round(44*w)),163,213))

        mesh = bpy.data.meshes.new(self.prefix+'lining')
        mesh.from_pydata(vertices, [], faces)
        mesh.update()
        assert not mesh.validate()
        mesh.materials.append(self.materials['lining'])
        uv = mesh.uv_layers.new(name='SurfaceUV')
        for f,(a,b,c,d) in zip(mesh.polygons,regions,strict=True):
            for index,x,y in zip(f.loop_indices,(a,b,b,a),(c,c,d,d)):
                uv.data[index].uv = (x/512,y/256)
        obj = bpy.data.objects.new(mesh.name,mesh)
        self.collection.objects.link(obj)
        return obj

    @property
    def replacements(self):
        return list(self.panes) + ['spandrels','piers']

    @property
    def archive(self):
        return tuple(self.panes.values()) + tuple(self.code+'_D3_'+part for part in
            ('aggregate_spandrels','end_piers','selected_internal_blinds'))

    def build(self):
        self.finishes()
        parts = []
        for index,key in enumerate(self.replacements):
            glass = key in self.panes
            obj = self.replace_finish(index,key, 'ribbon_glass' if glass else 'aggregate_concrete')
            obj['webGeometrySource'] = self.archive[index]
            if glass:
                obj.visible_shadow = False
            parts.append(obj)
        return [*parts,self.bays()]

    def verify_fit(self):
        same = self.retained(self.replacements)
        lining = bpy.data.objects[self.prefix+'lining']
        assert not lining.hide_render and len(lining.data.polygons)*2<1800
        def bvh(obj):
            return BVHTree.FromPolygons([obj.matrix_world@v.co for v in obj.data.vertices],
                                         [p.vertices[:] for p in obj.data.polygons])
        backing = bvh(lining)
        panes = [bvh(bpy.data.objects[self.prefix+key]) for key in self.panes]
        glass = bpy.data.materials[self.prefix+'ribbon_glass']
        assert glass['webClosedGlazing'] and .30 < glass['webOpacity'] < .38
        windows, shades, reveals = 0,0,0
        for center,u,n,width,level in courses(self.code):
            windows += 1
            for side in (-.74,-.32,0.,.32,.74):
                origin = center + side*(width-.46)/2*u
                depth = min(d for p in panes if (d:=p.ray_cast(origin,-n,2)[3]) is not None)
                assert abs(depth-.24)<.001,(self.code,windows,depth)
                hit = backing.ray_cast(origin,-n,2)[3]
                assert hit is not None and .37<hit<.93,(self.code,windows,hit)
                if abs(hit-.378)<.001:
                    shades += 1
                else:
                    reveals += 1
        assert windows==self.rows and min(shades,reveals)>windows//3
        return dict(retainedTriangles=same, bands=windows, paneChecks=windows*5,
                    clothHits=shades, revealHits=reveals, finish=self.check_image('lining',office_finish()))


class Pankhurst(Tower):
    code, rows, shift = 'PAN', 108, 0
    panes = {'five_panes':'GLASS181_PAN166_PAN_NEXT_ENVELOPE_five_module_glass',
             'ribbons':'GLASS181_PAN_NEXT_ENVELOPE_retained_recessed_window_bands'}


class Fawcett(Tower):
    code, rows, shift = 'FAW', 144, 3
    panes = {'ribbons':'FAW332_north_south_clear_glazing'}


EDITION = EntranceEdition(
    370, PREVIOUS/'LSE_campus_detailed_v369.blend',
    'db578ba3b05198b5f4370e3c5190b2054a2dd9d65dbe19a210e7b42f8ba2c2e6',
    PREVIOUS/'stage369', OUTPUT/'LSE_campus_detailed_v370.blend', OUTPUT/'stage370',
    'Pankhurst and Fawcett House upper ribbon windows, returns, blinds and cast panels',
    (Pankhurst,Fawcett),
)


def verify():
    raw = office_finish()
    verify_edition(EDITION, expected_images=[
        dict(name=cls.code+'370_lining.png',bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        for cls in EDITION.fronts])


if __name__=='__main__':
    build(EDITION)

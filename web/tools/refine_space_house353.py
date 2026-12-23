"""Rebuild the two Space House envelopes and skybridge on the existing site grid."""

from math import cos, sin, tau
from pathlib import Path
from types import SimpleNamespace
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon
import numpy as np

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_crown_house346 import face_key
from refine_lincoln_square324 import Batch, Edge, UP
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree

BASE = ROOT / 'result/blender/v352-verified/LSE_campus_detailed_v352.blend'
BASE_SHA = '88fdf2a9a6209aace78f7dfedbc7c21efd56c921fe861d1110d4c2b44ca36098'
BASE_PROOF = BASE.parent/'stage352'
TARGET = BASE.parent.with_name('v353-verified')
DESTINATION = TARGET/'LSE_campus_detailed_v353.blend'
OUTPUT = TARGET/'stage353'
COMPONENT = OUTPUT/'space-house/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT/'data/collections/space-house353/sources.json'
SOURCES = read(EVIDENCE)
SCOPE = SOURCES['scope']
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
PREFIX = 'SpaceHouse353_'
ARCHIVE = ['CONTEXT199_wall_f5efd9', 'CONTEXT199_roof_cfcac1']
GRADE, FIRST, STOREY = .067, 6.05, 3.055
BAYS, BLOCK_GRID = 48, 23
STEP = tau/BAYS
START = -.5*STEP
RING_LEVEL, CLUB_LEVEL = FIRST + STOREY*16, FIRST + STOREY*7
BRIDGE_LEVEL = FIRST + STOREY*2


class Site:
    """Local east and north follow the two sides of the existing Kingsway block."""

    def __init__(self):
        survey = SOURCES['registration']
        self.footprint = survey['outline']
        parcels = {b['id']: b for b in read(ROOT/survey['file'])['buildings']}
        assert parcels[self.footprint]['properties']['addr:housename'] == 'Space House'

        def ring(key):
            return np.array(parcels[survey[key]]['rings'][0])

        block = ring('block')
        self.origin = Vector((*block[0], 0.))
        self.north = Vector((*(block[3]-block[0]), 0.)).normalized()
        self.east = self.north.cross(UP)
        self.length = float(np.linalg.norm(block[3]-block[0]))
        self.width = float(np.mean((block[[4,5]]-block[0]) @ np.array(self.east.xy)))
        self.pitch = self.length/BLOCK_GRID
        self.start, self.end = 6*self.pitch, 8*self.pitch
        circle = ring('tower')
        matrix = np.column_stack((2*circle, np.ones(len(circle))))
        x,y,c = np.linalg.lstsq(matrix, (circle**2).sum(axis=1), rcond=None)[0]
        self.center = Vector((x,y,0.))
        self.radius = float((c+x*x+y*y)**.5)
        self.error = float(np.max(abs(np.linalg.norm(circle-[x,y],axis=1)-self.radius)))
        assert self.error < .16 and 20.5 < self.radius < 20.8
        bridge = ring('bridge')
        registrations = [self.at(0,self.start), self.at(0,self.end),
                         self.radial(-2,self.radius), self.radial(0,self.radius)]
        self.bridge_error = max(min(np.linalg.norm(bridge-np.array(v.xy),axis=1)) for v in registrations)
        assert self.bridge_error < .8, self.bridge_error

    def at(self,x,y,z=0.):
        return self.origin + x*self.east + y*self.north + z*UP

    def radial(self,i,r,z=0.):
        angle = START + i*STEP
        return self.center + (cos(angle)*self.east + sin(angle)*self.north)*r + z*UP

    def arc(self,i,r):
        return Edge(self.radial(i+1,r), self.radial(i,r))


def finishes():
    palette = {
        'precast_concrete': ((.667,.614,.527), .82),
        'soffit_concrete': ((.419,.381,.334), .93),
        'silver_granite': ((.496,.488,.460), .71),
        'satin_aluminium': ((.574,.598,.584), .38),
        'spandrel': ((.065,.081,.099), .52),
        'office_shade': ((.055,.076,.102), .92),
        'sunblind': ((.235,.269,.290), .91),
        'glazing': ((.233,.362,.486), .19),
        'roof_slate': ((.184,.191,.201), .82),
        'Pale campus paving': ((.478,.441,.386), .93),
    }
    result = {}
    for key,(rgb,roughness) in palette.items():
        mat = bpy.data.materials.new(PREFIX+key)
        if not mat.use_nodes:
            mat.use_nodes = True
        inputs = mat.node_tree.nodes['Principled BSDF'].inputs
        inputs['Base Color'].default_value = (*rgb,1.)
        inputs['Roughness'].default_value = roughness
        alpha = .46 if key == 'glazing' else 1.
        mat.diffuse_color = (*rgb,alpha)
        if key == 'glazing':
            inputs['Alpha'].default_value = alpha
            inputs['Transmission Weight'].default_value = .55
            mat.surface_render_method = 'DITHERED'
            mat['webClosedGlazing'], mat['webOpacity'] = True, alpha
        result[key] = mat
    return SimpleNamespace(**result, paving=result['Pale campus paving'])


class Shell(Batch):
    def __init__(self, role, site, materials):
        super().__init__(role)
        self.name = PREFIX + role
        self.site, self.m = site, materials

    def finish(self):
        obj = super().finish()
        obj['registeredFootprint'] = self.site.footprint
        return obj

    def disc(self, radius, z, material, upward=True):
        outline = [self.site.radial(i,radius,z) for i in range(BAYS)]
        self.face(outline if upward else outline[::-1],material)

    def band(self, inside, outside, material):
        """Connect successive rings. Each pair describes a radius and level."""
        for i in range(BAYS):
            self.face([self.site.radial(j,*p) for j,p in
                       [(i,inside),(i,outside),(i+1,outside),(i+1,inside)]],material)

    def beam(self, lower, upper, material):
        for i,a in enumerate(lower):
            j = (i+1)%len(lower)
            self.face([a, lower[j], upper[j], upper[i]], material)

    def floor(self,outline,z,material,upward=True):
        points = [self.site.at(x,y,z) for x,y in outline]
        self.face(points if upward else points[::-1], material)


def light_well(facade,glass,edge,x0,x1,z0,z1,depth,shade,divide=False):
    """One optical sheet per bay, with a setback for the backing and blinds."""
    m = facade.m
    glass.panel(edge,x0,x1,z0,z1,depth,m.glazing)
    facade.panel(edge,x0,x1,z0,z1,depth-.36,shade)
    if divide:
        mid = (x0+x1)/2
        facade.panel(edge,mid-.038,mid+.038,z0,z1,depth+.036,m.satin_aluminium)


def folded_lintel(body, index, level, crown=False, sill=False):
    """The real precast edge projects twice per bay and rises at the centre."""
    s, m = body.site, body.m
    outer = s.radius
    inner = outer-.84
    profiles = []
    for t in (0., .5, 1.):
        peak = t == .5
        rise = .195 if peak and not sill else 0.
        tip = outer + (.18 if peak else -.12)
        bottom = level-(.65 if sill else .30)+rise
        top = level+(.54 if crown else .078)+rise
        profiles.append([s.radial(index+t,r,z) for r,z in
                         [(inner,level-.39),(tip,bottom),(tip,top),(inner,level+.58 if crown else level+.11)]])
    for a,b in zip(profiles,profiles[1:]):
        for j,mat in enumerate([m.soffit_concrete,m.precast_concrete,m.precast_concrete]):
            body.face([a[j],b[j],b[j+1],a[j+1]],mat)


def tower_frame(body,glass):
    s,m=body.site,body.m
    r = s.radius
    for i in range(BAYS):
        for j in range(17):
            folded_lintel(body,i,FIRST+j*STOREY,crown=j==16,sill=j==0)
        # Each split fin tapers towards the middle of a storey.
        edge = s.arc(i,r-.84)
        for j in range(16):
            base = FIRST + j*STOREY
            top = base+STOREY
            profiles = []
            for t,outer,w in [(0.,r-.12,.052),(.50,r-.36,.039),(1.,r-.12,.052)]:
                z = base+t*STOREY
                profiles.append([s.radial(i+u,radius,z) for u,radius in
                                 [(-.04,r-.86),(-w,outer),(w,outer),(.04,r-.86)]])
            for bottom,upper in zip(profiles,profiles[1:]):
                for a in range(3):
                    body.face([bottom[a],bottom[a+1],upper[a+1],upper[a]],m.precast_concrete)
            if i in (BAYS-2,BAYS-1) and j<2:
                continue
            # Three-dimensional reveals cast a different edge at every azimuth.
            w = edge.length
            body.panel(edge,0,w,base+.10,base+.52,0,m.spandrel)
            body.panel(edge,0,w,base+.52,base+.619,.014,m.satin_aluminium)
            body.panel(edge,0,w,top-.51,top-.38,0,m.spandrel)
            shade = m.sunblind if (i*19+j*5)%29 in (0,1,7,26) else m.office_shade
            light_well(body,glass,edge,0,w,base+.619,top-.51,0,shade,True)
    body.disc(r-.84,FIRST-.39,m.soffit_concrete,False)


def circular_lobby(body,glass):
    s,m=body.site,body.m
    # Sixteen forks pick up successive sets of three units.
    def cross_section(index,radius,half_width,half_depth,z):
        center = s.radial(index,radius,z)
        normal = (center-s.center-z*UP).normalized()
        tangent = UP.cross(normal)
        return [center+normal*d*half_depth+tangent*u*half_width
                for d,u in [(1,-1),(1,1),(-1,1),(-1,-1)]]
    for i in range(0,BAYS,3):
        foot = cross_section(i-1,s.radius-2.5,.43,.92,GRADE)
        joint = cross_section(i-1,s.radius-1.4,.62,.80,3.12)
        body.beam(foot,joint,m.precast_concrete)
        body.face(joint,m.soffit_concrete)
        for sign in (-1,1):
            split = cross_section(i-1+sign*.139,s.radius-1.4,.32,.79,2.91)
            cap = cross_section(i-1+sign*1.21,s.radius-.93,.52,.80,FIRST-.45)
            body.beam(split,cap,m.precast_concrete)
    for i in range(BAYS):
        e = s.arc(i,s.radius-4.)
        entry = i in (35,36,37)
        light_well(body,glass,e,0,e.length,GRADE,FIRST-.39,0,m.office_shade,True)
        body.panel(e,0,.082,GRADE,FIRST-.39,.035,m.satin_aluminium)
        body.panel(e,0,e.length,3.16,3.32,.046,m.satin_aluminium)
        if entry:
            body.box(e,.025,e.length-.025,3.34,3.60,0,1.34,m.satin_aluminium)
            for x in (e.length*.46,e.length*.54):
                body.box(e,x-.024,x+.024,.8,1.47,.048,.102,m.satin_aluminium)
        else:
            body.panel(e,0,e.length,GRADE,.21,.046,m.spandrel)


def crown(body,glass):
    s,m=body.site,body.m
    deck,inner = RING_LEVEL+.58,s.radius-3.9
    roof = deck+3.37
    body.disc(s.radius-.84,deck,m.paving)
    # White guard with a slender cap sits inside the original zigzag parapet.
    rail = s.radius-.99
    body.band((rail,deck+1.02),(rail,deck),m.silver_granite)
    body.band((rail,deck+1.02),(rail+.10,deck+1.02),m.spandrel)
    for i in range(BAYS):
        e=s.arc(i,inner)
        light_well(body,glass,e,0,e.length,deck,roof,0,m.office_shade)
        body.panel(e,0,.112,deck,roof,.037,m.satin_aluminium)
        body.panel(e,0,e.length,deck+2.20,deck+2.29,.036,m.spandrel)
    body.band((inner+1.15,roof),(inner,roof),m.soffit_concrete)
    body.band((inner+1.15,roof+.43),(inner+1.15,roof),m.silver_granite)
    body.band((inner+.98,roof+.43),(inner+1.15,roof+.43),m.spandrel)
    body.band((inner+.98,roof+.24),(inner+.98,roof+.43),m.silver_granite)
    body.disc(inner+.98,roof+.24,m.roof_slate)


def tower(site,materials):
    concrete = Shell('tower',site,materials)
    glazing = Shell('tower_glazing',site,materials)
    tower_frame(concrete,glazing)
    circular_lobby(concrete,glazing)
    crown(concrete,glazing)
    return [concrete.finish(),glazing.finish()]


def slab_front(body,glass,west):
    s,m=body.site,body.m
    side = 0 if west else s.width
    a,b=s.at(side,0),s.at(side,s.length)
    edge=Edge(a,b) if west else Edge(b,a)
    # Combine the continuous coplanar courses before meshing. Keep the slots
    # behind the two bridge levels open from pier to pier.
    for i in range(BLOCK_GRID):
        x=i*s.pitch
        bottom=BRIDGE_LEVEL if west and i==7 else FIRST
        body.panel(edge,x,x+.145,bottom,CLUB_LEVEL,.017,m.silver_granite)
    for j in range(7):
        z=FIRST+j*STOREY
        spans=[(0,6),(8,BLOCK_GRID)] if west and j<2 else [(0,BLOCK_GRID)]
        for start,end in spans:
            a,b=start*s.pitch,end*s.pitch
            body.panel(edge,a,b,z,z+.164,0,m.silver_granite)
            body.panel(edge,a,b,z+.164,z+.68,-.023,m.spandrel)
            body.panel(edge,a,b,z+.68,z+.795,0,m.satin_aluminium)
            body.panel(edge,a,b,z+STOREY-.12,z+STOREY,0,m.silver_granite)
            body.panel(edge,a,b,z+2.59,z+2.65,-.008,m.satin_aluminium)
            glass.panel(edge,a,b,z+.795,z+STOREY-.12,-.051,m.glazing)
            for i in range(start,end):
                shade=m.sunblind if (i*5+j*19)%23 in (1,5,16) else m.office_shade
                body.panel(edge,i*s.pitch,(i+1)*s.pitch,z+.795,z+STOREY-.12,-.411,shade)
    body.panel(edge,0,s.length,FIRST-.65,FIRST,0,m.silver_granite)
    body.panel(edge,0,s.length,CLUB_LEVEL,CLUB_LEVEL+.29,0,m.silver_granite)


def stair_wall(body,glass,north):
    """Cut the stepped stair slots out of the end wall, including their stone returns."""
    s,m=body.site,body.m
    y=s.length if north else 0.
    a,b=s.at(0,y),s.at(s.width,y)
    edge=Edge(a,b) if north else Edge(b,a)
    # Alternating stair runs read as a continuous meander between the side piers.
    center=s.width*(.51 if north else .445)
    left,right=center-2.91,center+2.91
    body.panel(edge,0,left,FIRST-.65,CLUB_LEVEL+.29,0,m.silver_granite)
    body.panel(edge,right,s.width,FIRST-.65,CLUB_LEVEL+.29,0,m.silver_granite)
    body.panel(edge,left,right,FIRST-.65,FIRST,0,m.silver_granite)
    body.panel(edge,left,right,CLUB_LEVEL,CLUB_LEVEL+.29,0,m.silver_granite)
    xs=[left+x for x in (0,.83,1.63,3.87,4.95,5.82)]
    pattern=('###.#','#...#','..###','..#..')
    rows=[row if (j+int(north))%2==0 else row[::-1] for j in range(7) for row in pattern]
    for j,row in enumerate(rows):
        z=FIRST+j*STOREY/4
        for i,char in enumerate(row):
            a,b=xs[i:i+2]
            if char=='.':
                body.panel(edge,a,b,z,z+STOREY/4,0,m.silver_granite)
                continue
            light_well(body,glass,edge,a,b,z,z+STOREY/4,-.34,m.office_shade)
            vertices=[edge.point(u,v) for u,v in [(a,z),(a,z+STOREY/4),(b,z+STOREY/4),(b,z)]]
            for k,(dx,dy) in enumerate([(-1,0),(0,1),(1,0),(0,-1)]):
                if 0<=i+dx<5 and 0<=j+dy<len(rows) and rows[j+dy][i+dx]=='#':
                    continue
                p,q=vertices[k],vertices[(k+1)%4]
                body.face([q,p,p-edge.out*.34,q-edge.out*.34],m.soffit_concrete)


def glazed_box(body,glass,rect,z0,z1,stride,rail_height=None):
    s,m=body.site,body.m
    for i,p in enumerate(rect):
        edge=Edge(s.at(*rect[(i+1)%4]),s.at(*p))
        count=max(1,round(edge.length/stride))
        step=edge.length/count
        for j in range(count):
            u=j*step
            light_well(body,glass,edge,u,u+step,z0,z1,0,m.office_shade)
            body.panel(edge,u,u+.084,z0,z1,.03,m.satin_aluminium)
        if rail_height:
            body.panel(edge,0,edge.length,z0+rail_height,z0+rail_height+.12,.048,m.satin_aluminium)


def block(site,materials):
    s,m=site,materials
    body,glass=Shell('block',s,m),Shell('block_glazing',s,m)
    for side in (True,False):
        slab_front(body,glass,side)
        stair_wall(body,glass,side)
    w,l=s.width,s.length
    slab=[(0,0),(w,0),(w,l),(0,l)]
    body.floor(slab,FIRST-.65,m.soffit_concrete,False)
    body.floor(slab,CLUB_LEVEL+.29,m.paving)
    lobby=[(1.74,1.44),(w-2.1,1.44),(w-2.1,l-2.55),(1.74,l-2.55)]
    glazed_box(body,glass,lobby,GRADE,FIRST-.65,1.56,3.16)
    for x,y in [(1.03,1.12),(w-1.03,1.12),(1.03,l-2.55),(w-1.03,l-2.55)]:
        def column(z,size):
            return [s.at(x+dx*size,y+dy*size,z) for dx,dy in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        body.beam(column(GRADE,.385),column(4.27,.75),m.silver_granite)
        body.beam(column(4.27,.75),column(FIRST-.65,1.027),m.precast_concrete)
    for x in (0.,w):
        edge=Edge(s.at(x,0),s.at(x,l))
        for u in (s.start,s.end,s.pitch*14,s.pitch*20):
            body.box(edge,u-.39,u+.39,GRADE,FIRST-.65,.12 if x==w else -1.24,1.24 if x==w else -.12,m.silver_granite)
    # Roof clubhouse and terrace are recessed from the seven repeated floors below.
    retreat=[(2.33,8.75),(w-3.43,8.75),(w-3.43,l-3.8),(2.33,l-3.8)]
    roof=CLUB_LEVEL+3.62
    glazed_box(body,glass,retreat,CLUB_LEVEL+.29,roof,1.62,2.4)
    body.floor(retreat,roof+.28,m.roof_slate)
    body.beam([s.at(x,y,roof) for x,y in retreat],[s.at(x,y,roof+.28) for x,y in retreat],m.silver_granite)
    for i,p in enumerate(slab):
        e=Edge(s.at(*slab[(i+1)%4]),s.at(*p))
        glass.panel(e,.32,e.length-.32,CLUB_LEVEL+.29,CLUB_LEVEL+1.29,-.32,m.glazing)
        body.box(e,.30,e.length-.30,CLUB_LEVEL+1.29,CLUB_LEVEL+1.355,-.36,-.28,m.spandrel)
    return [body.finish(),glass.finish()]


def skybridge(s,m):
    body,glass=Shell('skybridge',s,m),Shell('skybridge_glazing',s,m)
    outline=[s.radial(-2,s.radius-.06),s.at(0,s.start),s.at(0,s.end),s.radial(0,s.radius-.06)]
    for z in (FIRST,FIRST+STOREY,BRIDGE_LEVEL):
        bottom=z-(.65 if z==FIRST else .27)
        bottom_ring=[v+UP*bottom for v in outline]
        top_ring=[v+UP*(z+.10) for v in outline]
        body.face(bottom_ring[::-1],m.soffit_concrete)
        body.face(top_ring,m.paving if z==BRIDGE_LEVEL else m.silver_granite)
        for i in (0,2):
            j=i+1
            body.face([bottom_ring[i],bottom_ring[j],top_ring[j],top_ring[i]],m.silver_granite)
            e=Edge(outline[j],outline[i])
            if z<BRIDGE_LEVEL:
                glass.panel(e,-.09,e.length+.09,z+.1,z+STOREY-.27,-.4,m.glazing)
                for post in range(7):
                    x=e.length*post/6
                    body.box(e,x-.045,x+.045,z+.1,z+STOREY-.27,-.45,-.34,m.satin_aluminium)
                body.panel(e,0,e.length,z+2.26,z+2.34,-.35,m.satin_aluminium)
            glass.panel(e,0,e.length,z+.1,z+1.08,-.04,m.glazing)
            body.box(e,0,e.length,z+1.08,z+1.15,-.084,0,m.spandrel)
    return [body.finish(),glass.finish()]


def forecourt(s,m):
    body=Shell('forecourt',s,m)
    # The northern edge bridges the observed 1.47 m overlap of the old generic
    # road with the block. A short step above the asphalt prevents coplanar flicker.
    ring=[s.at(x,y,GRADE) for x,y in reversed(SOURCES['registration']['boundary'])]
    for tri in tessellate_polygon([ring]):
        a,b,c = [ring[i] if isinstance(i,int) else i for i in tri]
        body.face([a,b,c] if (b-a).cross(c-a).z>0 else [a,c,b],m.paving)
    body.beam([p-UP*.117 for p in ring],ring,m.silver_granite)
    return body.finish()


def verify_parcel(site):
    """The two joined context batches must belong to exactly this one property."""
    def faces(objects):
        return {face_key(o.matrix_world @ o.data.vertices[i].co for i in face.vertices)
                for o in objects for face in o.data.polygons}
    parcel=[o for o in bpy.data.collections[COLLECTION].objects
            if o.name.startswith('Context_'+site.footprint+'_')]
    active=[bpy.data.objects[name] for name in ARCHIVE]
    assert len(parcel)==35 and all(o.hide_render for o in parcel)
    assert faces(parcel)==faces(active)
    assert sum(len(o.data.polygons) for o in active)==132


def verify_fit():
    site=Site()
    verify_parcel(site)
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVE)
    objects={o.name.removeprefix(PREFIX):o for o in bpy.data.collections[COLLECTION].objects
             if o.name.startswith(PREFIX)}
    assert len(objects)==7
    trees={key:ray_tree(obj) for key,obj in objects.items()}
    n_triangles=0
    for obj in objects.values():
        assert not obj.hide_render and obj['registeredFootprint']==site.footprint
        assert min(p.area for p in obj.data.polygons)>1e-6
        n_triangles+=sum(p.loop_total-2 for p in obj.data.polygons)
    assert n_triangles<37000, n_triangles

    def probe(part,edge,u,z,depth):
        eye=edge.point(u,z,1.50)
        point,normal,_,hit=trees[part+'_glazing'].ray_cast(eye,-edge.out,2.6)
        opaque=trees[part].ray_cast(eye,-edge.out,3.)[3]
        assert hit and abs(hit-(1.5-depth))<.002 and normal.dot(edge.out)>.998,(part,u,z,hit)
        assert opaque and abs(opaque-hit-.36)<.003,(part,u,z,opaque,hit)

    measured=0
    for i in range(BAYS):
        e=site.arc(i,site.radius-.84)
        for j in range(16):
            if i>=BAYS-2 and j<2:
                continue
            probe('tower',e,e.length*.27,FIRST+j*STOREY+1.65,0.)
            measured+=1
    block_count=0
    for west in (True,False):
        x=0 if west else site.width
        a,b=site.at(x,0),site.at(x,site.length)
        e=Edge(a,b) if west else Edge(b,a)
        for i in range(BLOCK_GRID):
            for j in range(7):
                if west and 6<=i<8 and j<2:
                    continue
                probe('block',e,(i+.49)*site.pitch,FIRST+j*STOREY+1.6,-.051)
                block_count+=1
    assert measured==764 and block_count==318
    for x in (-7.,-4.5,-2.):
        for y in (16.5,18.,19.5):
            p=site.at(x,y,1.)
            underside=trees['skybridge'].ray_cast(p,UP,9.)[0]
            assert underside and abs(underside.z-(FIRST-.65))<.002
            assert all(not t.ray_cast(p,UP,4.2)[0] for t in trees.values())
            for direction in (site.north,-site.north):
                for j in range(2):
                    hit=trees['skybridge_glazing'].ray_cast(p+UP*(FIRST+j*STOREY+.64),direction,6.)[0]
                    assert hit is not None
    for name,point,top in [('tower',site.center,RING_LEVEL+.58+3.37+.24),
                           ('block',site.at(9,39),CLUB_LEVEL+3.90)]:
        hit,normal,_,_=trees[name].ray_cast(point+UP*80,-UP,80)
        assert hit and normal.z>.99 and abs(hit.z-top)<.002
    paving=trees['forecourt']
    for x,y in [(-29,2),(-30,42),(-4,18),(18,24),(15,57),(1,56),(-47,16),(-50,20)]:
        point,n,_,_=paving.ray_cast(site.at(x,y,1.),-UP,1.1)
        assert point and abs(point.z-GRADE)<.001 and n.z>.99,(x,y)
    area=sum(p.area for p in objects['forecourt'].data.polygons if p.normal.z>.98)
    return {'triangles':n_triangles,'visibleRecessedTowerWindows':measured,
            'visibleBlockWindows':block_count,'protectedFootprintFaces':132,
            'towerRadiusMetres':round(site.radius,3),'maxTowerPlanResidualMetres':round(site.error,3),
            'maxBridgePlanResidualMetres':round(float(site.bridge_error),3),
            'bridgeClearanceMetres':round(FIRST-.65-GRADE,3),'bridgeWindowProbes':36,
            'clearPassageProbes':9,'podiumFootprintM2':round(area,2)}


def source_hashes():
    return {path.relative_to(ROOT).as_posix():sha(path) for path in
            [EVIDENCE,ROOT/SOURCES['registration']['file']]}


def baseline():
    prior=read(BASE_PROOF/'building-refinement.json')
    opened=read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE)==BASE_SHA==prior['sourceModelSha256']==opened['sourceModelSha256']
    assert opened['roomMembershipsProtected']==65
    return prior


def build():
    prior=baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    site=Site()
    verify_parcel(site)
    materials=finishes()
    objects=[*tower(site,materials),*block(site,materials),*skybridge(site,materials),forecourt(site,materials)]
    for name in ARCHIVE:
        assert not bpy.data.objects[name].hide_render
        bpy.data.objects[name].hide_render=True
    fit=verify_fit()
    print('SPACE_HOUSE_FIT',fit,flush=True)
    COMPONENT.parent.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    added={o.name:object_fingerprint(o) for o in objects}
    graphs={mat.name:material_fingerprint(mat) for mat in vars(materials).values()}
    write(AUDIT,{'version':353,'building':'CONTEXT','destinationCollection':COLLECTION,
                 'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),
                 'componentSha256':sha(COMPONENT),'archivedObjects':ARCHIVE,'addedObjects':list(added),
                 'changedObjects':[],'addedFingerprints':added,'newMaterialGraphs':graphs,
                 'sourceHashes':source_hashes(),'fit':fit,'scope':SCOPE,'limitations':SOURCES['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,
              reports=[('CONTEXT',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],version=353,scope=SCOPE)
    path=OUTPUT/'building-refinement.json'
    record=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key]=prior[key]
    write(path,record)


def verify_campus():
    prior,audit=baseline(),read(AUDIT)
    assert audit['sourceHashes']==source_hashes() and audit['componentSha256']==sha(COMPONENT)
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,
                             [('CONTEXT',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'CONTEXT':audit},protected_independent_rooms=prior['retainedIndependentRooms'])


if __name__=='__main__':
    build()

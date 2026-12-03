"""Recover Lincoln Square's photographed Carey Street corner and stepped silhouette."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))

from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden, update_scene
from refine_clements_asphalt_apron318 import contains, signed_area
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v323-verified/LSE_campus_detailed_v323.blend'
BASE_SHA = 'e4154b41238f94f929b15a509e9a5e2b8680dca8e79a181377afe870ac90694a'
OUT = ROOT / 'result/blender/lincoln-square324'
COMPONENT = OUT / 'component.blend'
REFERENCES = ROOT / 'data/collections/lincoln-square324/sources.json'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
SCENE = '00_CAMPUS_COMPLETE'
OSM = 'relation/15475912'
OLD = 'Context_' + OSM
NAME = 'LincolnSquare324_'
UP = Vector((0., 0., 1.))
GRADE = .024
WALL_TOP = 19.42
LEVELS = (GRADE, 3.18, 6.30, 9.49, 12.68, 15.87, WALL_TOP)
CAREY = {3: 11, 8: 4, 9: 6}
FOOTWAY = ('SITE316_footway_outside_Grange_Court', 'SITE217_mapped_footway_edge',
           'SITE217_mapped_footway_body', 'STREET227_Asphalt_clipped_beneath_retained_stone')
VIEWS = {
    'carey-corner': ((109.4, 23.8, 4.3), (116., 36.3, 6.1), 21.),
    'carey-overview': ((74., 13.0, 44.), (133., 38.5, 14.5), 32.),
}

# Three architect axonometrics establish the six-storey street wall and three
# receding rows above it. Dimensions here are registered estimates, in the
# local coordinate frame of the Portugal Street edge, not floor surveys.
UPPER_TIERS = (
    (WALL_TOP, 22.94, (
        ((5.0, 2.8), (79.2, 2.8), (79.1, 15.0), (11.0, 15.0)),
        ((68.6, 15.0), (79.1, 15.0), (78.9, 47.6), (68.6, 47.6)),
        ((30.5, 39.25), (68.6, 39.25), (68.6, 50.45), (30.5, 47.9)),
        ((11., 15.0), (29.0, 15.0), (29.0, 41.0), (23.0, 37.0)),
    )),
    (22.94, 26.30, (
        ((8.7, 4.9), (76.7, 4.9), (76.7, 13.3), (14.2, 13.3)),
        ((70.8, 15.8), (77.0, 15.8), (76.7, 46.0), (70.8, 46.0)),
        ((33.0, 41.0), (65.0, 41.0), (65.0, 48.2), (33.0, 46.6)),
        ((14.4, 16.0), (27.8, 16.0), (27.8, 37.7), (23.0, 35.6)),
    )),
    (26.30, 29.50, (
        ((12.0, 6.8), (41.0, 6.8), (41.0, 12.1), (15.2, 12.1)),
        ((46.0, 6.8), (74.2, 6.8), (74.2, 12.1), (46.0, 12.1)),
        ((72.0, 17.4), (75.4, 17.4), (75.4, 37.6), (72.0, 37.6)),
        ((19.4, 21.2), (26.1, 21.2), (26.1, 34.6), (23.1, 33.6)),
    )),
    (29.50, 32.62, (
        ((19.4, 8.0), (37.3, 8.0), (37.3, 11.0), (19.4, 11.0)),
        ((51.0, 8.3), (70.2, 8.3), (70.2, 10.8), (51.0, 10.8)),
    )),
)


class Edge:
    def __init__(self, a, b):
        self.a = Vector((*a[:2], 0.))
        delta = Vector((*b[:2], 0.)) - self.a
        self.length = delta.length
        self.along = delta.normalized()
        self.out = UP.cross(self.along)

    def point(self, u, z, offset=0.):
        return self.a + self.along*u + UP*z + self.out*offset

    def plan(self, point):
        d = point - self.a
        return Vector((d.dot(self.along), d.dot(self.out)))


class Batch:
    def __init__(self, key):
        self.name = NAME + key
        self.vertices, self.polygons, self.materials, self.slots = [], [], [], []

    def face(self, points, material):
        if material not in self.materials:
            self.materials.append(material)
        start = len(self.vertices)
        self.vertices.extend(points)
        self.polygons.append(tuple(range(start, len(self.vertices))))
        self.slots.append(self.materials.index(material))

    def panel(self, edge, u0,u1,z0,z1,depth,material):
        if u1-u0 > 1e-5 and z1-z0 > 1e-5:
            self.face([edge.point(u,z,depth) for u,z in ((u0,z0),(u0,z1),(u1,z1),(u1,z0))],material)

    def box(self, edge, u0,u1,z0,z1,d0,d1,material):
        lo,hi = [[edge.point(u,z,d) for u,d in ((u0,d0),(u1,d0),(u1,d1),(u0,d1))]
                 for z in (z0,z1)]
        self.face(hi,material)
        self.face(list(reversed(lo)),material)
        for i in range(4):
            j=(i+1)%4
            self.face((lo[i],lo[j],hi[j],hi[i]),material)

    def finish(self):
        mesh = bpy.data.meshes.new(self.name + '_mesh')
        mesh.from_pydata(self.vertices, [], self.polygons)
        mesh.update()
        for material in self.materials:
            mesh.materials.append(material)
        uv = mesh.uv_layers.new(name='MetricUV')
        for polygon,slot in zip(mesh.polygons,self.slots,strict=True):
            polygon.material_index = slot
            sideways = UP.cross(polygon.normal)
            for loop in polygon.loop_indices:
                p=mesh.vertices[mesh.loops[loop].vertex_index].co
                uv.data[loop].uv = (p.dot(sideways.normalized()),p.z) if sideways.length > .5 else p.xy
        obj=bpy.data.objects.new(self.name,mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        obj['registeredFootprint'] = OSM
        return obj


def footprint():
    record = next(r for r in read(SITE)['buildings'] if r['id']==OSM)
    assert record['properties']['addr:housename'] == 'Lincoln Square'
    return record


def edges():
    ring=footprint()['rings'][0]
    return [Edge(p,q) for p,q in zip(ring,ring[1:]+ring[:1])]


def prior_names():
    return sorted(o.name for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(OLD+'_'))


def make_materials():
    finishes = {
        'warm_limestone': ((.655,.584,.478),.88),
        'street_granite': ((.48,.428,.354),.95),
        'silver_stone': ((.75,.728,.67),.81),
        'dark_metal': ((.057,.060,.062),.52),
        'window_shade': ((.043,.050,.056),.92),
        'roof_slate': ((.300,.304,.288),.88),
        'Yorkstone_paving': ((.503,.468,.397),.93),
        'planter_red': ((.315,.044,.028),.78),
        'soil': ((.082,.065,.044),.98),
        'hedge_foliage': ((.112,.164,.054),.92),
        'glazing': ((.244,.283,.291),.27),
    }
    result={}
    for key,(colour,roughness) in finishes.items():
        mat=bpy.data.materials.new(NAME+key)
        mat.use_nodes=True
        mat.diffuse_color=(*colour,.48 if key=='glazing' else 1.)
        bsdf=mat.node_tree.nodes.get('Principled BSDF')
        bsdf.inputs['Base Color'].default_value=(*colour,1.)
        bsdf.inputs['Roughness'].default_value=roughness
        if key=='glazing':
            bsdf.inputs['Alpha'].default_value=.48
            bsdf.inputs['Transmission Weight'].default_value=.55
            mat.surface_render_method='DITHERED'
            mat['webClosedGlazing'],mat['webOpacity']=True,.48
        result[key]=mat
    return result


def wall_opening(batch, edge, span, z_range, opening, materials, wall):
    u0,u1=span
    lo,hi=z_range
    a,b,c,d=opening
    for values in ((u0,a,lo,hi),(b,u1,lo,hi),(a,b,lo,c),(a,b,d,hi)):
        batch.panel(edge,*values,0.,wall)
    corners=((a,c),(a,d),(b,d),(b,c))
    for i,(u,z) in enumerate(corners):
        v,w = corners[(i+1)%4]
        batch.face((edge.point(u,z),edge.point(v,w),edge.point(v,w,-.235),edge.point(u,z,-.235)),wall)
    batch.panel(edge,a,b,c,d,-.49,materials['window_shade'])


def window(facade, glass, edge, a,b,c,d, materials, depth, divide=True):
    metal=materials['dark_metal']
    face=materials['glazing']
    frame=.052
    glass.panel(edge,a+frame,b-frame,c+frame,d-frame,depth-.014,face)
    for x0,x1,z0,z1 in ((a,b,c,c+frame),(a,b,d-frame,d),
                         (a,a+frame,c,d),(b-frame,b,c,d)):
        facade.panel(edge,x0,x1,z0,z1,depth,metal)
    if divide:
        mid=(a+b)/2
        facade.panel(edge,mid-.025,mid+.025,c,d,depth,metal)


def balcony(facade,edge,a,b,c,d,depth,metal,count):
    facade.box(edge,a,b,c,c+.045,depth-.025,depth+.015,metal)
    facade.box(edge,a,b,d-.042,d,depth-.025,depth+.015,metal)
    for i in range(count):
        pos=a+(b-a)*(i+.5)/count
        facade.panel(edge,pos-.009,pos+.009,c,d,depth,metal)


def source_windows(index,width):
    count=CAREY[index]
    pitch=width/count
    for bay in range(count):
        center=pitch*(bay+.5)
        for level,(low,high) in enumerate(zip(LEVELS,LEVELS[1:])):
            south=index==3
            projecting=level>=2 and ((south and bay%3!=0) or (index==9 and bay in (0,2,4)))
            portal=level<2 and ((index==8 and bay==1) or (south and bay==5))
            draw_width=(.83 if portal else .69 if level<2 or south else .58 if projecting else .52)*pitch
            z0=low+(.05 if portal else .18 if level==0 else .25)
            z1=high-(.11 if portal else .43 if level==0 else .42)
            nominal=.49 if projecting else .135 if level==1 and not portal else -.219
            yield bay,level,(bay*pitch,(bay+1)*pitch),(low,high),(center-draw_width/2,center+draw_width/2,z0,z1),nominal,portal


def streetwall(objects, materials, mapped):
    facade,glass=objects['street_wall'],objects['clear_glazing']
    stone,granite,dark,pale=(materials[k] for k in ('warm_limestone','street_granite','dark_metal','silver_stone'))
    for i,edge in enumerate(mapped):
        if i not in CAREY:
            facade.panel(edge,0.,edge.length,GRADE,LEVELS[2],0.,stone)
            facade.panel(edge,0.,edge.length,LEVELS[2],WALL_TOP,0.,stone)
            continue
        for bay,level,span,z_range,opening,depth,portal in source_windows(i,edge.length):
            a,b,c,d=opening
            wall_opening(facade,edge,span,z_range,opening,materials,granite if level==0 else stone)
            window(facade,glass,edge,a,b,c,d,materials,depth)
            if depth>0:
                trim=pale if level==1 else dark
                facade.box(edge,a-.07,b+.07,c-.07,c+.015,-.045,depth+.06,trim)
                facade.box(edge,a-.07,b+.07,d-.018,d+.06,-.045,depth+.06,trim)
                for u in (a,b):
                    facade.box(edge,u-.048,u+.048,c,d,-.055,depth+.025,trim)
                if level>=2:
                    for u in (a+.08,b-.08):
                        jamb=(edge.point(u,c+.045),edge.point(u,c+.045,depth-.018),
                              edge.point(u,d-.06,depth-.018),edge.point(u,d-.06))
                        glass.face(jamb[::-1] if u==a+.08 else jamb,materials['glazing'])
                    if level<5:
                        bottom,top=d+.062,z_range[1]+.186
                        front=depth+.025
                        facade.panel(edge,a-.047,b+.047,bottom,top,front,dark)
                        profile=((bottom,front),(top,front),(top,0.),(bottom,0.))
                        for u,points in ((a-.047,profile[::-1]),(b+.047,profile)):
                            facade.face([edge.point(u,z,offset) for z,offset in points],dark)
                balcony(facade,edge,a+.06,b-.06,c+.065,c+(.95 if level>=2 else .73),depth+.029,dark,10)
            if portal and level==1:
                facade.box(edge,a-.14,b+.14,c-.16,c+.019,-.21,.7,dark)
        for z in (LEVELS[2],WALL_TOP-.19):
            facade.box(edge,0.,edge.length,z,z+.13,-.04,.12,stone)
    inner=footprint()['rings'][1]
    for a,b in zip(inner,inner[1:]+inner[:1]):
        wall=Edge(a,b)
        facade.panel(wall,0.,wall.length,GRADE,WALL_TOP,0.,stone)


def terraces(roof,materials,north):
    for triangle in footprint()['triangles']:
        points=[Vector((*p[:2],WALL_TOP)) for p in triangle]
        if signed_area([p.xy for p in points])<0:
            points.reverse()
        roof.face(points,materials['roof_slate'])
    for lower,upper,wings in UPPER_TIERS:
        for border in wings:
            points=[north.point(u,upper,-depth) for u,depth in border][::-1]
            roof.face(points,materials['roof_slate'])
            for a,b in zip(points,points[1:]+points[:1]):
                edge=Edge(a,b)
                if edge.length<4.5:
                    roof.panel(edge,0.,edge.length,lower,upper,0.,materials['warm_limestone'])
                    continue
                count=round(edge.length/3.15)
                pitch=edge.length/count
                for bay in range(count):
                    u=bay*pitch
                    lo,hi=lower+.21,upper-.34
                    left,right=u+pitch*.19,u+pitch*.81
                    for args in ((u,left,lower,upper),(right,u+pitch,lower,upper),
                                 (left,right,lower,lo),(left,right,hi,upper)):
                        roof.panel(edge,*args,0.,materials['silver_stone'])
                    for u,v in ((left,left+.042),(right,right-.042)):
                        jamb=(edge.point(u,lo),edge.point(u,hi),
                              edge.point(v,hi,-.12),edge.point(v,lo,-.12))
                        roof.face(jamb if v>u else jamb[::-1],materials['dark_metal'])
                    roof.panel(edge,left+.042,right-.042,lo,hi,-.12,materials['dark_metal'])


def paving_area(edge):
    outline=[Vector(p) for p in ((.048,.006),(edge.length-.048,.006),
                                  (edge.length-.048,2.61),(.048,2.61))]
    occupied=[]
    for name in FOOTWAY:
        obj=bpy.data.objects.get(name)
        if obj is None:
            continue
        vertices=[obj.matrix_world@v.co for v in obj.data.vertices]
        obj.data.calc_loop_triangles()
        for tri in obj.data.loop_triangles:
            corners=[vertices[i] for i in tri.vertices]
            if max(p.z for p in corners)<GRADE-.004 or min(p.z for p in corners)>GRADE+.015:
                continue
            poly=[edge.plan(p) for p in corners]
            if (min(p.x for p in poly)>edge.length or max(p.x for p in poly)<0 or
                min(p.y for p in poly)>2.62 or max(p.y for p in poly)<0 or
                abs(signed_area(poly))<1e-8):
                continue
            occupied.append(poly)
    coords,faces=[],[]
    for poly in (outline,*occupied):
        if signed_area(poly)<0:
            poly=list(reversed(poly))
        faces.append(tuple(range(len(coords),len(coords)+len(poly))))
        coords.extend(poly)
    coords,_,found,*_=delaunay_2d_cdt(coords,[],faces,0,.00001)
    for ids in found:
        points=[coords[i] for i in ids]
        mean=sum(points,Vector((0.,0.)))/len(points)
        if (contains(mean,outline) and not any(contains(mean,poly) for poly in occupied)
            and abs(signed_area(points))>1e-6):
            yield points


def streetscape(paving,planters,materials,mapped):
    for i in (8,9):
        edge=mapped[i]
        for poly in paving_area(edge):
            if signed_area(poly)>0:
                poly.reverse()
            paving.face([edge.point(u,GRADE,d) for u,d in poly],materials['Yorkstone_paving'])
        placements=(.17,.7,.89) if i==8 else (.16,.32,.51,.72,.88)
        for j,fraction in enumerate(placements):
            x=edge.length*fraction
            half=1.10 if (i==9 and j%2) else .8
            red=materials['planter_red']
            planters.box(edge,x-half,x+half,GRADE,GRADE+.49,.083,.61,red)
            for z in (.07,.17,.27,.37,.47):
                planters.box(edge,x-half-.026,x+half+.026,z,z+.036,.063,.638,red)
            planters.box(edge,x-half+.055,x+half-.055,.495,.525,.135,.57,materials['soil'])
            for k in range(round(half*3)+2):
                u=x-half+.15+(2*half-.30)*k/(round(half*3)+1)
                z=.632+.038*math.sin(k*3.1+j)
                coords=[edge.point(u+du,z+dz,.35+depth) for du,dz,depth in
                        ((-.18,0.,0.),(0.,0.,-.204),(.19,0.,0.),(0.,0.,.208),
                         (0.,.125,0.),(0.,-.118,0.))]
                for a,b in zip(range(4),(1,2,3,0)):
                    planters.face((coords[a],coords[b],coords[4]),materials['hedge_foliage'])
                    planters.face((coords[b],coords[a],coords[5]),materials['hedge_foliage'])


def visibility(added, archives, active):
    for name in archives:
        obj=bpy.data.objects[name]
        obj.hide_render=active
        set_layer_hidden(obj,active)
    for obj in added:
        obj.hide_render=not active
        set_layer_hidden(obj,not active)
    update_scene()


def verify_fit():
    update_scene()
    scene=bpy.data.scenes[SCENE]
    graph=bpy.context.evaluated_depsgraph_get()
    mapped=edges()
    glass=bpy.data.objects[NAME+'clear_glazing']
    pavement=bpy.data.objects[NAME+'footway_infill']
    found={'registeredFacadeProbes':0,'windowDepthProbes':0,'infillSurfaceProbes':0,
           'retainedRoadProbes':0,'roofSetbackProbes':0,'openCourtyardProbes':0}
    for i in CAREY:
        edge=mapped[i]
        # One ray per physical pane along the preserved street-wall bearings.
        for _,_,span,z_range,(a,b,c,d),depth,_ in source_windows(i,edge.length):
            offset=a+(b-a)*.32
            z=c+(d-c)*.77
            hit,pt,_,_,obj,_=scene.ray_cast(graph,edge.point(offset,z,1.03),-edge.out,distance=1.8)
            assert hit and obj==glass and abs((pt-edge.point(offset,z)).dot(edge.out)-(depth-.014))<.001,(i,offset,z,obj)
            found['windowDepthProbes']+=1
        pitch=edge.length/CAREY[i]
        for bay in range(CAREY[i]):
            low=edge.point(pitch*(bay+.035),.81,.078)
            hit,pt,_,_,obj,_=scene.ray_cast(graph,low,-edge.out,distance=.14)
            assert hit and obj.name==NAME+'street_wall' and abs((pt-low).length-.078)<.001,(i,bay,obj)
            found['registeredFacadeProbes']+=1
    area=0.
    for polygon in pavement.data.polygons:
        point=pavement.matrix_world@polygon.center
        area+=polygon.area
        hit,pt,_,_,obj,_=scene.ray_cast(graph,point+UP*.038,-UP,distance=.08)
        assert hit and obj.name in (pavement.name,NAME+'red_planters') and abs(pt.z-GRADE)<.0001
        found['infillSurfaceProbes']+=1
    for i in (8,9):
        edge=mapped[i]
        for fraction in (.13,.35,.65,.85):
            hit,_,_,_,obj,_=scene.ray_cast(graph,edge.point(edge.length*fraction,1.1,3.65),-UP,distance=1.25)
            assert hit and obj.name==FOOTWAY[-1],(i,fraction,obj)
            found['retainedRoadProbes']+=1
    portugal=mapped[-1]
    for _,upper,wings in UPPER_TIERS:
        for wing in wings:
            u=sum(p[0] for p in wing)/len(wing)
            depth=sum(p[1] for p in wing)/len(wing)
            hit,point,_,_,obj,_=scene.ray_cast(graph,portugal.point(u,upper+.012,-depth),-UP,distance=.02)
            assert hit and obj.name==NAME+'stepped_roofs' and abs(point.z-upper)<.0001
            found['roofSetbackProbes']+=1
    for u,depth in ((49.,24.),(53.,33.)):
        hit,_,_,_,obj,_=scene.ray_cast(graph,portugal.point(u,33.7,-depth),-UP,distance=33.7-WALL_TOP+.05)
        assert not hit, obj
        found['openCourtyardProbes']+=1
    group=[o for o in bpy.data.collections[COLLECTION].objects if o.name.startswith(NAME)]
    for obj in group:
        obj.data.calc_loop_triangles()
    triangles=sum(len(o.data.loop_triangles) for o in group)
    # Infill occupies exposed strips of the mapped footway. Its area is bounded
    # by the surveyed edge length and the width up to the retained carriageway.
    strip_limit=sum(mapped[i].length for i in (8,9))*2.61
    assert triangles<15500 and 0.<area<strip_limit,(triangles,area,strip_limit)
    assert all(bpy.data.objects[name].hide_render for name in prior_names())
    return {**found,'triangles':triangles,'exteriorWallsRetired':len(prior_names())-1,
            'westFootwayLengthMetres':round(sum(mapped[i].length for i in (8,9)),3),
            'footwayInfillSquareMetres':round(area,3),'newImageTextures':0}


def open_baseline():
    assert sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    update_scene()


def build():
    open_baseline()
    OUT.mkdir(parents=True,exist_ok=True)
    source=read(REFERENCES)
    refs={row['path']:row['sha256'] for row in source['references'] if 'path' in row}
    refs[str(REFERENCES.relative_to(ROOT))]=sha(REFERENCES)
    assert all(sha(ROOT/path)==digest for path,digest in refs.items())
    archives=prior_names()
    assert len(archives)==19
    mapped=edges()
    for i,edge in enumerate(mapped):
        obj=bpy.data.objects[f'{OLD}_wall_0_{i}']
        world=[obj.matrix_world@v.co for v in obj.data.vertices]
        for u in (0.,edge.length):
            assert min((p-edge.point(u,0.)).length for p in world)<.00008
    batches={key:Batch(key) for key in ('street_wall','clear_glazing','stepped_roofs','footway_infill','red_planters')}
    mats=make_materials()
    streetwall(batches,mats,mapped)
    terraces(batches['stepped_roofs'],mats,mapped[-1])
    streetscape(batches['footway_infill'],batches['red_planters'],mats,mapped)
    new=[batch.finish() for batch in batches.values()]
    visibility(new,archives,True)
    fit=verify_fit()
    bpy.data.libraries.write(str(COMPONENT),set(new),fake_user=True,compress=True)
    pos,target,_=VIEWS['carey-corner']
    web=lambda p: [p[0],p[2],-p[1]]
    write(OUT/'audit.json',{'version':324,'building':'CONTEXT','baselineSha256':BASE_SHA,
          'destinationCollection':COLLECTION,'componentPath':str(COMPONENT.relative_to(ROOT)),
          'componentSha256':sha(COMPONENT),'addedObjects':[obj.name for obj in new],
          'archivedObjects':archives,'changedObjects':[],
          'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in new},
          'newMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in new for mat in obj.data.materials},
          'sourceHashes':refs,'sources':source['references'],'fit':fit,'scope':source['scope'],
          'limitations':source['limitations'],'gallerySuggestions':[{
              'code':'CAMPUS','name':'lincoln-square-carey-corner','label':'Lincoln Square沿Carey Street街角',
              'view':{'position':web(pos),'target':web(target),'fov':61},
          }]})
    print('LINCOLN_SQUARE324_BUILT',fit,flush=True)


def review():
    open_baseline()
    audit=read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (source,loaded):
        assert set(source.objects)==set(audit['addedObjects'])
        loaded.objects=list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    visibility(loaded.objects,audit['archivedObjects'],True)
    assert verify_fit()==audit['fit']
    scene=bpy.data.scenes[SCENE]
    camera_data=bpy.data.cameras.new('Lincoln Square review lens')
    scene.camera=bpy.data.objects.new(camera_data.name,camera_data)
    scene.collection.objects.link(scene.camera)
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=8,True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1056,728,100
    scene.render.image_settings.file_format='PNG'
    views={}
    for name,(position,target,lens) in VIEWS.items():
        scene.camera.location=position
        scene.camera.rotation_euler=(Vector(target)-Vector(position)).to_track_quat('-Z','Y').to_euler()
        camera_data.lens=lens
        for state,active in (('before',False),('after',True)):
            visibility(loaded.objects,audit['archivedObjects'],active)
            path=OUT/f'{state}-{name}.png'
            scene.render.filepath=str(path)
            bpy.ops.render.render(write_still=True)
            views[str(path.relative_to(ROOT))]=sha(path)
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-lincoln-square-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views,
    })
    print('LINCOLN_SQUARE324_REOPENED',flush=True)


if __name__=='__main__':
    review() if '--review' in sys.argv else build()

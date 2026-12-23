"""Reconstruct four adjoining Kingsway street elevations in the native campus."""

from math import atan2, cos, pi, sin
from pathlib import Path
from types import SimpleNamespace
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import integrate, object_fingerprint, update_scene
from refine_crown_house346 import face_key, ledge, profiles as crown_profiles, roof_edges
from refine_lincoln_square324 import Batch, Edge, UP, wall_opening, window
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'result/blender/v346-verified/LSE_campus_detailed_v346.blend'
BASE_SHA = '210cac57d257466b5ff62f7a32bf8a52f3c0119f88f72574d21157e9405bd6b6'
BASE_PROOF = BASE.parent/'stage346'
NATIVE = BASE.parent.with_name('v347-verified')
OUTPUT = NATIVE/'stage347'
DESTINATION = NATIVE/'LSE_campus_detailed_v347.blend'
COMPONENT = OUTPUT/'west-kingsway/component.blend'
AUDIT = COMPONENT.with_name('audit.json')
EVIDENCE = ROOT/'data/collections/kingsway-frontage347/sources.json'
COLLECTION = '01_CITY_CONTEXT_estimated_heights'
SCOPE = 'Four registered west Kingsway elevations with their photographed bay patterns, shops and roof profiles.'
PREFIX = 'WestKingsway347_'
NORTH, AWDRY, CORNER = '123314483', '670986547', '123314481'
WALLS, CROWN_ROOF = 'CrownHouse346_retained_context', 'CrownHouse346_retained_roof_with_corner_setback'
ARCHIVE = [WALLS, CROWN_ROOF, 'CrownHouse346_retained_Ingersoll_wall',
           *(f'Context_way/{osm}_roof' for osm in (NORTH, AWDRY)),
           *(f'Context_way/{AWDRY}_wall_0_{index}' for index in range(14))]
EAVES = {'York': 28.9, 'Imperial': 29.32, 'Awdry': 27.02, 'Ingersoll': 28.6}
RIDGES = {'York': 33.55, 'Imperial': 33.91, 'Awdry': 30.65, 'Ingersoll': 34.0}
INSETS = {'York': 2.35, 'Imperial': 2.27, 'Awdry': 2.08, 'Ingersoll': 2.19}
SEVEN = tuple((i+.5)/7 for i in range(7))
YORK_CENTRES = (.114, .250, .385, .520, .655, .790, .925)
INGERSOLL_CENTRES = (.062, .215, .365, .515, .665, .815, .947)


def batch(name):
    result = Batch(name)
    result.name = PREFIX+name
    return result


def registration():
    evidence = read(EVIDENCE)['registration']
    original = {item['id']: item['rings'][0] for item in read(ROOT/evidence['nativeFootprints'])['buildings']
                if item['id'] in {f'way/{i}' for i in (NORTH, AWDRY, CORNER)}}
    rings = {name: [Vector((x, y, 0.)) for x, y in original[f'way/{name}']] for name in (NORTH, AWDRY, CORNER)}
    start, boundary, end = evidence['yorkImperialStations']
    fraction = (boundary-start)/(end-start)
    north = rings[NORTH]
    join = north[2].lerp(north[3], fraction)
    rear = north[1].lerp(north[0], fraction)
    awdry = rings[AWDRY][6:] + rings[AWDRY][:6]
    street, crown, _, _ = crown_profiles()
    ingersoll = [street.a, crown[0].a]
    assert (awdry[-1]-north[4]).length < .003 and (awdry[1]-street.a).length < .003
    return {'York': [north[2], join, rear, north[1]],
            'Imperial': [join, *north[3:], north[0], rear],
            'Awdry': awdry, 'Ingersoll': ingersoll}, rings[CORNER]


def make_finishes():
    specs = {
        'York_limestone': ((.542,.504,.437), .85), 'Imperial_limestone': ((.653,.603,.517), .87),
        'Awdry_limestone': ((.624,.579,.510), .84), 'Ingersoll_limestone': ((.660,.620,.534), .86),
        'limestone_trim': ((.714,.665,.570), .78), 'slate': ((.105,.117,.124), .76),
        'dark_metal': ((.095,.088,.078), .49), 'ivory_metal': ((.518,.521,.469), .55),
        'window_shade': ((.126,.137,.142), .94), 'glazing': ((.239,.287,.329), .23),
        'granite': ((.247,.227,.201), .82), 'awning': ((.318,.039,.038), .73),
    }
    result = {}
    for key, (color, roughness) in specs.items():
        material = bpy.data.materials.new(PREFIX+key)
        material.use_nodes = True
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes.get('Principled BSDF')
        shader.inputs['Base Color'].default_value = (*color, 1.)
        shader.inputs['Roughness'].default_value = roughness
        material.diffuse_color = (*color, 1.)
        if 'limestone' in key:
            coordinates = nodes.new('ShaderNodeTexCoord')
            grain = nodes.new('ShaderNodeTexNoise')
            grain.inputs['Scale'].default_value = 4.6
            ramp = nodes.new('ShaderNodeValToRGB')
            for stop, tone in zip(ramp.color_ramp.elements, (.96, 1.04), strict=True):
                stop.color = (*(component*tone for component in color), 1.)
            links.new(coordinates.outputs['Object'], grain.inputs['Vector'])
            links.new(grain.outputs['Fac'], ramp.inputs[0])
            links.new(ramp.outputs['Color'], shader.inputs['Base Color'])
            relief = nodes.new('ShaderNodeBump')
            relief.inputs['Distance'].default_value = .01
            relief.inputs['Strength'].default_value = .13
            links.new(grain.outputs['Fac'], relief.inputs['Height'])
            links.new(relief.outputs['Normal'], shader.inputs['Normal'])
        if key == 'glazing':
            shader.inputs['Alpha'].default_value = .49
            shader.inputs['Transmission Weight'].default_value = .50
            material.diffuse_color = (*color, .49)
            material['webClosedGlazing'], material['webOpacity'] = True, .49
        result[key] = material
    return result


def rectangle(body, glass, edge, span, levels, opening, mats, stone, columns=2, transom=None):
    a, b, low, high = opening
    wall_opening(body, edge, span, levels, opening, mats, stone)
    window(body, glass, edge, a, b, low, high, mats, -.225, divide=False)
    metal = mats['dark_metal']
    for i in range(1, columns):
        x = a+(b-a)*i/columns
        body.panel(edge, x-.032, x+.032, low, high, -.224, metal)
    if transom is not None:
        body.panel(edge, a, b, transom-.034, transom+.034, -.223, metal)
    body.box(edge, a-.08, b+.08, low-.10, low, -.033, .13, mats['limestone_trim'])


def aperture_ring(body, glass, edge, span, levels, x, z, radius, mats, stone):
    left, right = span
    low, high = levels
    angles = sorted({i*pi/12 for i in range(-12, 12)} |
                    {atan2(y-z, u-x) for u in span for y in levels})
    rim, boundary = [], []
    for theta in angles:
        u, v = cos(theta), sin(theta)
        tx = ((right if u > 0 else left)-x)/u if abs(u)>.00001 else float('inf')
        tz = ((high if v > 0 else low)-z)/v if abs(v)>.00001 else float('inf')
        distance = min(tx, tz)
        assert distance > radius+.05
        boundary.append((x+u*distance,z+v*distance))
        rim.append((u,v))
    for i, (u,v) in enumerate(rim):
        j = (i+1) % len(rim)
        un,vn = rim[j]
        a,b = (x+u*radius,z+v*radius), (x+un*radius,z+vn*radius)
        body.face((edge.point(*boundary[i]),edge.point(*a),edge.point(*b),edge.point(*boundary[j])),stone)
        tip_a, tip_b = (x+u*(radius+.12),z+v*(radius+.12)), (x+un*(radius+.12),z+vn*(radius+.12))
        body.face((edge.point(*tip_a,.055),edge.point(*a,.055),edge.point(*b,.055),edge.point(*tip_b,.055)),mats['limestone_trim'])
        body.face((edge.point(*a,.055),edge.point(*a,-.24),edge.point(*b,-.24),edge.point(*b,.055)),mats['limestone_trim'])
    points = [(x+u*radius,z+v*radius) for u,v in reversed(rim)]
    body.face([edge.point(u,v,-.49) for u,v in points],mats['window_shade'])
    glass.face([edge.point(u,v,-.239) for u,v in points], mats['glazing'])
    body.panel(edge,x-.032,x+.032,z-radius+.018,z+radius-.018,-.224,mats['dark_metal'])
    body.panel(edge,x-radius+.018,x+radius-.018,z-.032,z+.032,-.224,mats['dark_metal'])


def row(body, glass, edge, levels, lights, centres, widths, mats, stone, columns=2, rounds=()):
    length = edge.length
    for i, (centre, width) in enumerate(zip(centres, widths, strict=True)):
        start = (centres[i-1]+centre)/2 if i else 0.
        end = (centre+centres[i+1])/2 if i<len(centres)-1 else 1.
        span = start*length,end*length
        if i in rounds:
            aperture_ring(body,glass,edge,span,levels,centre*length,sum(lights)/2,width*length/2,mats,stone)
        else:
            a,b = (centre-width/2)*length,(centre+width/2)*length
            transom = lights[0]+.31*(lights[1]-lights[0]) if lights[1]-lights[0] > 1.18 else None
            rectangle(body,glass,edge,span,levels,(a,b,*lights),mats,stone,columns,transom)


def street_base(body, glass, edge, name, mats):
    stone = mats[name+'_limestone']
    openings = ((.055,.390),(.458,.560),(.640,.955))
    if name == 'Awdry':
        openings = ((.020,.020+6.59/edge.length),(.567,.951))
    elif name == 'Ingersoll':
        openings = ((.035,.127),(.182,.499),(.542,.944))
    length = edge.length
    for i,(left,right) in enumerate(openings):
        start = (openings[i-1][1]+left)*length/2 if i else 0.
        end = (right+openings[i+1][0])*length/2 if i<len(openings)-1 else length
        a,b = left*length,right*length
        separate_door = (i==1 and name in ('York','Imperial')) or (i==0 and name=='Ingersoll')
        rectangle(body,glass,edge,(start,end),(0.,4.3),(a,b,.17,3.69),mats,stone,2 if separate_door else 4,2.88)
        rectangle(body,glass,edge,(start,end),(4.3,8.0),(a,b,4.60,7.24),mats,stone,2 if separate_door else 5,5.52)
    ledge(body,(edge,),3.94,4.24,.14,mats['granite'])
    ledge(body,(edge,),7.66,8.0,.29,mats['limestone_trim'])
    if name=='Awdry':
        a,b = .016*length,.519*length
        front, back = ((a,2.92,1.12),(b,2.92,1.12)), ((a,3.72,.045),(b,3.72,.045))
        body.face([edge.point(*p) for p in (front[0],front[1],back[1],back[0])],mats['awning'])
        body.box(edge,a,b,2.81,2.94,1.09,1.13,mats['awning'])


def flat_front(body, glass, edge, name, mats):
    stone = mats[name+'_limestone']
    if name=='York':
        centres = YORK_CENTRES
        widths = (.075, *(.089,)*5, .075)
        spans = ((8.,11.90,8.92,11.28), (11.90,15.46,12.46,15.04),
                 (15.46,18.93,16.09,18.36), (18.93,22.31,19.42,21.91),
                 (22.31,25.50,22.83,24.81), (25.50,28.9,26.08,28.31))
        rounds = {3:(0,6)}
    elif name=='Imperial':
        centres, widths = SEVEN, (.085,)*7
        spans = ((8.,11.72,8.61,11.09), (11.72,15.59,12.35,15.08),
                 (15.59,19.44,16.25,18.93), (19.44,23.38,20.12,22.91),
                 (23.38,26.17,24.04,25.65), (26.17,29.32,26.82,28.90))
        rounds = {}
        mats = mats | {'dark_metal':mats['ivory_metal']}
    else:
        centres, widths = INGERSOLL_CENTRES, (.065, *(.094,)*5, .065)
        spans = ((8.,11.62,8.80,11.04), (11.62,15.40,12.13,14.89),
                 (15.40,19.74,16.01,19.36), (19.74,23.75,20.20,23.26),
                 (23.75,26.23,24.13,25.82), (26.23,28.6,26.78,28.02))
        rounds = {}
        mats = mats | {'dark_metal':mats['ivory_metal']}
    for index,(low,high,z0,z1) in enumerate(spans):
        row(body,glass,edge,(low,high),(z0,z1),centres,widths,mats,stone,3,rounds.get(index,()))
        if index in (0,3,4,5):
            ledge(body,(edge,),high-.18,high,.29 if index>=3 else .19,mats['limestone_trim'])
    for first,second in zip(centres,centres[1:]):
        x=(first+second)*edge.length/2
        body.box(edge,x-.15,x+.15,spans[1][0]+.10,spans[3][1]-.19,-.03,.19,mats['limestone_trim'])
        body.box(edge,x-.25,x+.25,spans[3][1]-.44,spans[3][1]-.19,-.04,.238,mats['limestone_trim'])
    if name=='York':
        for center in (centres[0],centres[-1]):
            x=center*edge.length
            body.box(edge,x-1.01,x+1.01,11.68,11.94,-.08,.51,mats['limestone_trim'])
            body.box(edge,x-.95,x+.95,12.35,12.45,.44,.50,mats['dark_metal'])
            for i in range(-3,4):
                u=x+i*.25
                body.box(edge,u-.012,u+.012,11.94,12.35,.44,.49,mats['dark_metal'])


def awdry_front(body, glass, edge, mats):
    stone = mats['Awdry_limestone']
    positions = ((0.,0.),(.073,0.),(.143,.42),(.301,.67),(.399,.69),(.459,.39),(.489,0.),
                 (.526,0.),(.561,.39),(.624,.67),(.782,.64),(.904,.38),(.966,0.),(1.,0.))
    points = [edge.point(fraction*edge.length,0.,depth) for fraction,depth in positions]
    segments = [Edge(a,b) for a,b in zip(points,points[1:])]
    levels = ((8.,11.48),(11.48,15.01),(15.01,18.56),(18.56,22.08),(22.08,25.56))
    for segment in segments:
        if segment.length < .72:
            body.panel(segment,0.,segment.length,8.,25.56,0.,stone)
            continue
        for low,high in levels:
            a,b=.10*segment.length,.90*segment.length
            rectangle(body,glass,segment,(0.,segment.length),(low,high),(a,b,low+.36,high-.57),
                      mats,stone,2 if segment.length>1.10 else 1,high-1.13)
    for level in levels:
        ledge(body,segments,level[1]-.31,level[1],.23,mats['limestone_trim'])
    for bow in (points[1:7],points[7:-1]):
        cap(body,bow,25.56,mats['limestone_trim'])
        cap(body,bow,8.,mats['limestone_trim'],upward=False)
    row(body,glass,edge,(25.56,EAVES['Awdry']),(25.77,26.64),(.25,.5,.75),(.18,.13,.18),mats,stone,2)


def cap(body, ring, level, material, upward=True):
    points = [Vector((point.x,point.y,level)) for point in ring]
    for fill in tessellate_polygon([points]):
        triangle = [points[corner] if isinstance(corner,int) else corner for corner in fill]
        a,b,c = triangle
        normal = (b-a).cross(c-a).z
        if abs(normal)>1e-6:
            body.face(triangle if (normal>0)==upward else triangle[::-1],material)


def slate_roof(body, glass, ring, edge, name, mats):
    eave, ridge, inset = EAVES[name], RIDGES[name], INSETS[name]
    slate, trim = mats['slate'], mats['limestone_trim']
    a,b = edge.a,edge.point(edge.length,0.)
    upper = [a-edge.out*inset,b-edge.out*inset,*ring[2:]]
    for i in range(len(ring)):
        j=(i+1)%len(ring)
        lower_side = Edge(ring[i],ring[j])
        if i:
            body.panel(lower_side,0.,lower_side.length,0.,eave,0.,mats[name+'_limestone'])
        body.face((ring[i]+UP*eave,upper[i]+UP*ridge,upper[j]+UP*ridge,ring[j]+UP*eave),slate)
    cap(body,upper,ridge,slate)
    dormers(body,glass,edge,name,mats)


def dormers(body, glass, edge, name, mats):
    eave, ridge, inset = EAVES[name], RIDGES[name], INSETS[name]
    if name=='Awdry':
        centres,width,peaks=(.267,.748),.30,{0,1}
    elif name=='Ingersoll':
        centres,width,peaks=INGERSOLL_CENTRES[1:-1],.108,{0,4}
    else:
        centres,width,peaks=(YORK_CENTRES if name=='York' else SEVEN),.108,({0,6} if name=='York' else set())
    shade = mats['slate']; trim = mats['limestone_trim']
    face = Edge(edge.point(0.,0.,-.11),edge.point(edge.length,0.,-.11))
    for index, x in enumerate(centres):
        a,b = ((x-width/2)*edge.length,(x+width/2)*edge.length)
        low, high = eave+1.03, eave+3.11
        taper = eave+3.43 if name!='Awdry' else eave+3.31
        lo = -.11-inset*(low-eave)/(ridge-eave)
        hi = -.11-inset*(taper-eave)/(ridge-eave)
        rectangle(body,glass,face,(a,b),(low,taper),(a+.135,b-.135,low+.13,high-.18),mats,trim,3,low+.64)
        for side in (a,b):
            p=(face.point(side,low),face.point(side,taper),edge.point(side,taper,hi),edge.point(side,low,lo))
            body.face(p if side==b else p[::-1],shade)
        body.face((face.point(a,taper),edge.point(a,taper,hi),edge.point(b,taper,hi),face.point(b,taper)),shade)
        if index in peaks:
            centre=(a+b)/2
            peak=taper+(.86 if name=='Awdry' else .35)
            body.face((face.point(a,taper),face.point(centre,peak),face.point(b,taper)),trim)
            for side in (a,b):
                p=(face.point(side,taper),face.point(centre,peak),edge.point(centre,taper,hi),edge.point(side,taper,hi))
                body.face(p if side==a else p[::-1],shade)


def crown_roof_connection(body, glass, edge, corner, mats):
    eave,ridge,inset=(EAVES['Ingersoll'],RIDGES['Ingersoll'],INSETS['Ingersoll'])
    a,b=edge.a,edge.point(edge.length,0.)
    first,join=a-edge.out*inset,b-edge.out*inset
    body.face((a+UP*eave,first+UP*ridge,join+UP*ridge,b+UP*eave),mats['slate'])
    body.face((b+UP*eave,b+UP*ridge,join+UP*ridge),mats['slate'])
    body.face((a+UP*eave,a+UP*ridge,first+UP*ridge),mats['slate'])
    _, shifted = roof_edges()
    roof = [first,join,b,*shifted,*corner[3:]]
    cap(body,roof,ridge+.16,mats['slate'])
    for i in range(len(roof)):
        x,y=roof[i],roof[(i+1)%len(roof)]
        body.face((x+UP*ridge,x+UP*(ridge+.16),y+UP*(ridge+.16),y+UP*ridge),mats['slate'])
    dormers(body,glass,edge,'Ingersoll',mats)


def covered_wall_keys():
    keys=set()
    for index in range(9):
        source=bpy.data.objects[f'Context_way/{NORTH}_wall_0_{index}']
        keys.add(face_key(source.matrix_world @ v.co for v in source.data.vertices))
    return keys


def retained_context():
    source=bpy.data.objects[WALLS]
    result=source.copy()
    result.data=source.data.copy()
    result.name=PREFIX+'retained_neighbourhood'
    bpy.data.collections[COLLECTION].objects.link(result)
    mesh=bmesh.new()
    mesh.from_mesh(result.data)
    keys=covered_wall_keys()
    drop=[face for face in mesh.faces if face_key(result.matrix_world @ v.co for v in face.verts) in keys]
    assert len(drop)==9
    bmesh.ops.delete(mesh,geom=drop,context='FACES_ONLY')
    bmesh.ops.delete(mesh,geom=[v for v in mesh.verts if not v.link_faces],context='VERTS')
    mesh.to_mesh(result.data)
    mesh.free()
    result.data.update()
    return result


def build_geometry():
    profiles,corner=registration()
    mats=make_finishes()
    objects=[]
    for name,ring in profiles.items():
        edge=Edge(*ring[:2]); body,glass=batch(name+'_facade'),batch(name+'_glazing')
        street_base(body,glass,edge,name,mats)
        if name=='Awdry':
            awdry_front(body,glass,edge,mats)
        else:
            flat_front(body,glass,edge,name,mats)
        if name=='Ingersoll':
            crown_roof_connection(body,glass,edge,corner,mats)
        else:
            slate_roof(body,glass,ring,edge,name,mats)
        for item in (body,glass):
            obj=item.finish()
            obj['registeredFootprint']='way/'+(AWDRY if name=='Awdry' else CORNER if name=='Ingersoll' else NORTH)
            obj['frontageAddress']=name+' House'
            objects.append(obj)
    return [*objects,retained_context()]


def face_keys(obj):
    return {face_key(obj.matrix_world @ obj.data.vertices[i].co for i in p.vertices):p.material_index for p in obj.data.polygons}


def verify_fit():
    profiles,_=registration()
    assert all(bpy.data.objects[key].hide_render for key in ARCHIVE)
    remaining=bpy.data.objects[PREFIX+'retained_neighbourhood']
    assert face_keys(remaining)=={key:index for key,index in face_keys(bpy.data.objects[WALLS]).items() if key not in covered_wall_keys()}
    marks={
        'York': ((.488,2.2),(.108,20.55),(.522,17.03),(.652,27.11),(.782,31.46)),
        'Imperial': ((.489,2.2),(.21,6.25),(.498,14.02),(.65,24.93),(.79,31.38)),
        'Awdry': ((.26,2.30),(.741,6.65),(.23,12.84),(.72,20.64),(.746,29.0)),
        'Ingersoll': ((.065,2.2),(.368,13.27),(.520,16.81),(.672,21.32),(.66,30.38)),
    }
    verified, failed = {}, []
    for name,ring in profiles.items():
        edge=Edge(*ring[:2]); facade=bpy.data.objects[PREFIX+name+'_facade']
        glazings=bpy.data.objects[PREFIX+name+'_glazing']; tree=ray_tree(glazings); wall=ray_tree(facade)
        for fraction,z in marks[name]:
            viewer=edge.point(edge.length*fraction,z,2.1)
            _,_,_,distance=tree.ray_cast(viewer,-edge.out,4.)
            _,_,_,cladding=wall.ray_cast(viewer,-edge.out,4.)
            if distance is None or (cladding is not None and distance>=cladding+.001):
                failed.append((name,fraction,z,distance,cladding))
        triangles=sum(p.loop_total-2 for o in (facade,glazings) for p in o.data.polygons)
        verified[name]={'frontageMetres':round(edge.length,3),'visibleRecessedWindowProbes':len(marks[name]),'triangles':triangles}
    assert not failed, failed
    assert sum(row['triangles'] for row in verified.values())<17000, verified
    return {'buildings':verified,'retainedContextPanels':len(remaining.data.polygons)}


def source_hashes():
    readback=read(EVIDENCE)
    registration_data=readback['registration']
    paths=[EVIDENCE,ROOT/registration_data['file'],ROOT/registration_data['nativeFootprints']]
    paths.extend(ROOT/source['file'] for source in readback['sources'] if 'file' in source)
    return {p.relative_to(ROOT).as_posix():sha(p) for p in paths}


def baseline():
    prior=read(BASE_PROOF/'building-refinement.json'); verification=read(BASE_PROOF/'independent-verification.json')
    assert sha(BASE)==BASE_SHA==prior['sourceModelSha256']==verification['sourceModelSha256']
    assert verification['roomMembershipsProtected']==65
    return prior


def build():
    prior=baseline()
    assert not DESTINATION.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    original_materials=set(bpy.data.materials.keys())
    objects=build_geometry()
    for key in ARCHIVE:
        bpy.data.objects[key].hide_render=True
    fit=verify_fit()
    COMPONENT.parent.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),compress=True,fake_user=True)
    added={obj.name:object_fingerprint(obj) for obj in objects}
    new=sorted(set(bpy.data.materials.keys())-original_materials)
    write(AUDIT,{'version':347,'building':'CONTEXT','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
                 'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
                 'archivedObjects':ARCHIVE,'addedObjects':list(added),'changedObjects':[],
                 'addedFingerprints':added,'newMaterialGraphs':{key:material_fingerprint(bpy.data.materials[key]) for key in new},
                 'replacementMaterialBindings':{objects[-1].name:list(objects[-1].data.materials.keys())},
                 'sourceHashes':source_hashes(),'fit':fit,'scope':SCOPE,'limitations':read(EVIDENCE)['limitations']})
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,baseline_proof=BASE_PROOF,
              reports=[('CONTEXT',AUDIT.relative_to(ROOT).as_posix(),COLLECTION)],version=347,scope=SCOPE)
    path=OUTPUT/'building-refinement.json'
    record=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene','retainedIndependentRooms'):
        record[key]=prior[key]
    write(path,record)


def verify_campus():
    prior=baseline(); audit=read(AUDIT)
    assert audit['sourceHashes']==source_hashes() and audit['componentSha256']==sha(COMPONENT)
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,[('CONTEXT',SimpleNamespace(verify_fit=verify_fit),None)],
                             {'CONTEXT':audit},protected_independent_rooms=prior['retainedIndependentRooms'])


if __name__=='__main__':
    build()

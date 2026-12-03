"""Continue the photographed Grange Court footway beside the Library."""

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
from integrate_exterior_round194 import object_fingerprint
from refine_lincoln_fields_approaches310 import MeshBatch, RoadSurface, activate, simple_material
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v322-verified/LSE_campus_detailed_v322.blend'
BASE_SHA = 'd5f482c227133c937016ac220df42917f2520bcdab9d3c76341d8a8dd55c365c'
OUT = ROOT / 'result/blender/grange-court-north323'
SOURCES = ROOT / 'data/collections/grange-court-north323/sources.json'
COMPONENT = OUT / 'component.blend'
SITE = ROOT / 'result/blender/site_geometry.json'
COLLECTION = '03_PUBLIC_REALM'
GROUND = 'SITE216_Expanded_flat_map_datum'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
FLOOR_SOURCES = (
    'SITE316_footway_outside_Grange_Court', 'SITE217_mapped_footway_edge',
    'SITE316_Grange_Court_paving_and_access_covers',
    'SITE321_asphalt_footways_without_duplicate_Remnant_crossing', ROAD,
)
CONTROLS = (*FLOOR_SOURCES, 'SITE316_Grange_Court_iron_railing', 'SITE316_Grange_Court_stone_plinth',
            'LRB196_FINISH_LRB_V109_facade_wall_0_10', 'LRB196_FINISH_LRB_V109_facade_wall_0_8')
ASPHALT = 'Road asphalt'
IRON = 'SITE_V47_iron'
STONE = 'SITE323_Grange_Court_weathered_stone'
CAP = 'SITE323_Grange_Court_stone_cap'
MARK = 'SITE323_Grange_Court_reflector'
PALETTE = {STONE:(.228,.235,.196), CAP:(.30,.298,.266), MARK:(.418,.304,.020)}
NAMES = ('SITE323_Grange_Court_asphalt_shoulders', 'SITE323_Grange_Court_stone_bases',
         'SITE323_Grange_Court_ironwork', 'SITE323_Grange_Court_cycle_hoops')
UP = Vector((0, 0, 1))
GRADE = .024

# Offsets follow the paved corridor and the inward turn at the Library's
# projecting north wing. They are checked against the actual retained walls.
EDGES = ((-1.10,-.72,1.30), (1.25,-1.73,1.65), (7.4,-2.35,1.78),
         (44.8,-2.10,1.78), (46.80,-2.05,1.78), (48.23,-.74,1.78),
         (63.90,-.71,1.78), (66.35,-.73,1.72), (69.00,-.72,1.72))
RACKS = (13.4,14.85,16.30,17.75,19.20,20.65)


class Court:
    def __init__(self):
        road = next(row for row in read(SITE)['roads'] if row['id'] == 'way/4075812')
        assert road['properties']['surface'] == 'asphalt'
        points = [Vector((*xy,0)) for xy in road['geometry']['coordinates']]
        self.start = points[1]
        self.axis = (points[-1]-self.start).normalized()
        self.east = self.axis.cross(UP)

    def world(self, s, l, z=GRADE):
        return self.start + s*self.axis + l*self.east + z*UP

    def local(self, v):
        xy = v-self.start
        return Vector((xy.dot(self.axis), xy.dot(self.east)))


def levels(s):
    for (a,left,right),(b,left_end,right_end) in zip(EDGES,EDGES[1:]):
        if a <= s <= b:
            ratio = (s-a)/(b-a)
            return (left+(left_end-left)*ratio, right+(right_end-right)*ratio)
    raise ValueError(s)


def area(points):
    return sum(a.cross(b) for a,b in zip(points,points[1:]+points[:1]))*.5


def inside(point, polygon):
    x,y = point
    return sum((a.y>y)!=(b.y>y) and x < a.x+(b.x-a.x)*(y-a.y)/(b.y-a.y)
               for a,b in zip(polygon,polygon[1:]+polygon[:1]))%2


def nearby_paving(frame):
    """Project retained co-level surfaces so shoulders fit without overlap."""
    for name in FLOOR_SOURCES:
        obj = bpy.data.objects[name]
        mesh = obj.data
        mesh.calc_loop_triangles()
        local = [frame.local(obj.matrix_world@vertex.co) for vertex in mesh.vertices]
        for triangle in mesh.loop_triangles:
            ring = [local[i] for i in triangle.vertices]
            if max(v.x for v in ring)<-1.101 or min(v.x for v in ring)>69.001:
                continue
            if max(v.y for v in ring)<-2.35 or min(v.y for v in ring)>1.78:
                continue
            if abs(area(ring))>1e-8:
                yield ring


def infill(frame):
    outline = [Vector((s,l)) for s,l,_ in EDGES] + [Vector((s,r)) for s,_,r in reversed(EDGES)]
    existing = list(nearby_paving(frame))
    points,faces = [],[]
    for ring in (outline,*existing):
        faces.append(tuple(range(len(points),len(points)+len(ring))))
        points.extend(ring if area(ring)>0 else reversed(ring))
    vertices,_,triangles,*_ = delaunay_2d_cdt(points,[],faces,0,.00001)
    paving = MeshBatch(NAMES[0])
    for triangle in triangles:
        ring = [vertices[i] for i in triangle]
        middle = sum(ring,Vector((0,0)))/3
        if abs(area(ring))<1e-6 or not inside(middle,outline) or any(inside(middle,p) for p in existing):
            continue
        points = [frame.world(*p) for p in ring]
        if (points[1]-points[0]).cross(points[2]-points[0]).z<0:
            points.reverse()
        paving.append(points,((0,1,2),),ASPHALT)
    return paving.finish()


def beam(batch, a, b, width, depth, material, capped=True):
    along = (b-a).normalized()
    # Ground-parallel guide avoids a singular basis on vertical pickets.
    side = (UP if abs(along.z)<.96 else Vector((1,0,0))).cross(along).normalized()
    up = along.cross(side)
    points = [center + x*width/2*side + y*depth/2*up for center in (a,b)
              for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))]
    faces = [(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
    if capped:
        faces.extend(((3,2,1,0),(4,5,6,7)))
    batch.append(points,faces,material)


def roundel(batch, frame, station, offset, height):
    points, faces = [], []
    for side in (-1,1):
        start = len(points)
        for j in range(8):
            phase = math.tau*j/8
            for radius in (.077,.060):
                points.append(frame.world(station+radius*math.sin(phase),offset+side*.008,
                                          height+radius*math.cos(phase)))
        for j in range(8):
            k = (j+1)%8
            ring = (start+2*j,start+2*k,start+2*k+1,start+2*j+1)
            faces.append(ring if side>0 else ring[::-1])
    batch.append(points,faces,IRON)


def fence(frame, stone, rail, stations, side):
    def offset(s):
        border = levels(s)[side]
        return border-.27 if side else border-.09

    def post(s,z):
        return frame.world(s,offset(s),z)

    plinth_top, cap_top = (.530,.615) if side else (.242,.302)
    lower, top = (cap_top+.14,1.805) if side else (cap_top+.096,1.430)
    base_half,cap_half = (.137,.176) if side else (.090,.114)
    for a,b in zip(stations,stations[1:]):
        contour = [frame.world(s,offset(s)+ell) for s,ell in
                   ((a,-base_half),(b,-base_half),(b,base_half),(a,base_half))]
        stone.prism(contour,-.053,plinth_top,STONE)
        contour = [frame.world(s,offset(s)+ell) for s,ell in
                   ((a,-cap_half),(b,-cap_half),(b,cap_half),(a,cap_half))]
        stone.prism(contour,plinth_top,cap_top,CAP)
        for z in (lower,top,top-.20) if not side else (lower,top):
            beam(rail,post(a,z),post(b,z),.034,.034,IRON)
    for a,b in zip(stations,stations[1:]):
        count = max(1,math.ceil((b-a)/.145))
        for i in range(1,count):
            s = a + (b-a)*i/count
            # Open lower/upper ends enter the horizontal members.
            peak = top+.050 if side else top-.186
            beam(rail,post(s,lower+.005),post(s,peak),.019,.019,IRON,capped=side==1)
        if not side:
            for i in range(int((b-a)/.28)):
                s = a + (i+.53)*.28
                roundel(rail,frame,s,offset(s),top-.102)
    for s in stations:
        beam(rail,post(s,cap_top-.009),post(s,top+.081),.046,.052,IRON)


def street_edges(frame):
    stone,rail,hoops = (MeshBatch(name) for name in NAMES[1:])
    fence(frame,stone,rail,(-1.06,1.25,7.4,15,24,33,42,46.8,48.23,56,62.7),1)
    # The Library side starts after the surviving southern stone section.
    fence(frame,stone,rail,(9.8,17,25,33,41,46.8,48.23,54,60.7),0)
    for s in RACKS:
        l = 1.17
        profile = [(-.32,GRADE),(-.32,.76),(-.29,.875),(-.19,.92),(.19,.92),
                   (.29,.875),(.32,.76),(.32,GRADE)]
        for (u,z),(v,h) in zip(profile,profile[1:]):
            beam(hoops,frame.world(s+u,l,z),frame.world(s+v,l,h),.042,.042,IRON)
        for u in (-.32,.32):
            beam(hoops,frame.world(s+u,l,.68),frame.world(s+u,l,.724),.045,.045,MARK)
    return [batch.finish() for batch in (stone,rail,hoops)]


def hit(scene, graph, point, z=.163):
    found, location, normal, _, obj, _ = scene.ray_cast(graph,point+UP*z,-UP,distance=z+.17)
    assert found, tuple(point)
    return obj.name,location.z,normal.z


def lower_counts(frame):
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    samples = [(s,l) for s in range(3,64) for l in (-.66,-.34,0,.50,1.0,1.31)]
    empty = sum(hit(scene,graph,frame.world(s,l,0))[0]==GROUND for s,l in samples)
    return {'tested':len(samples), 'bareDatum':empty}


def verify_fit():
    frame = Court()
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    road = RoadSurface()
    sample_count = 0
    maximum_grade_error = 0.0
    for j in range(265):
        s = -.98 + j*.25
        # 1.28 m verified strip inside the narrowed part of the lane.
        for l in (-.63,-.32,0,.32,.63):
            point = frame.world(s,l,0)
            name,z,normal = hit(scene,graph,point)
            assert name in (*FLOOR_SOURCES,NAMES[0]) and normal>.99, (s,l,name,normal)
            maximum_grade_error = max(maximum_grade_error,abs(z-GRADE))
            obstructed,*_ = scene.ray_cast(graph,point+UP*(GRADE+.012),UP,distance=2.10)
            assert not obstructed,(s,l)
            sample_count += 1
    shoulders = 0
    paving = bpy.data.objects[NAMES[0]]
    mesh = paving.data
    mesh.calc_loop_triangles()
    for polygon in mesh.polygons:
        for weights in ((1/3,1/3,1/3),(.59,.22,.19),(.21,.63,.16),(.19,.16,.65)):
            probe = sum((mesh.vertices[i].co*w for i,w in zip(polygon.vertices,weights)),Vector())
            # Plinth strips can cover the outer edge; the raw roadway cannot.
            assert not road.supports(Vector((probe.x,probe.y,0))), tuple(probe)
            owner,_,_ = hit(scene,graph,Vector((probe.x,probe.y,0)),.110)
            assert not owner.startswith('LRB'), tuple(probe)
            shoulders += 1
    for s in (67.15,67.80,68.35):
        for l in (-.60,0,.64,1.40):
            point = frame.world(s,l,0)
            assert hit(scene,graph,point)[0]==ROAD,(s,l)
    for s in RACKS:
        for shift in (-.32,.32):
            point = frame.world(s+shift,1.135,0)
            name,z,_ = hit(scene,graph,point,.065)
            assert name==NAMES[0] and abs(z-GRADE)<4e-5,(s,name,z)
    tris = 0
    for name in NAMES:
        mesh = bpy.data.objects[name].data
        mesh.calc_loop_triangles()
        tris += len(mesh.loop_triangles)
    assert 75 < sum(p.area for p in paving.data.polygons)<180
    assert maximum_grade_error<.00005 and tris<18000
    return {'clearWalkingProbes':sample_count,'walkingProbeLengthMetres':66.0,
            'verifiedCentralStripMetres':1.26,'maximumGradeDifferenceMetres':round(maximum_grade_error,6),
            'shoulderAndRoadExclusionProbes':shoulders,'preservedRoadProbes':12,'cycleHoops':len(RACKS),
            'asphaltInfillSquareMetres':round(sum(p.area for p in paving.data.polygons),3),'triangles':tris,
            'addedImageTextures':0}


def open_baseline():
    assert sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    activate()


def transform_plan():
    manifest = read(SOURCES)
    hashes = {str(SOURCES.relative_to(ROOT)):sha(SOURCES)}
    for source in manifest['references']:
        if 'path' in source:
            assert sha(ROOT/source['path'])==source['sha256']
            hashes[source['path']] = source['sha256']
    return manifest,hashes


def cameras(frame):
    return {
        'library-walk':(frame.world(32.2,0,2.8),frame.world(16.9,-.04,1.0),48),
        'carey-join':(frame.world(65.8,1.25,4.75),frame.world(57.1,-.16,.58),50),
    }


def build():
    manifest,hashes = transform_plan()
    open_baseline()
    frame = Court()
    old = lower_counts(frame)
    assert old['bareDatum']>115,old
    protected = {name:object_fingerprint(bpy.data.objects[name]) for name in CONTROLS}
    for name,color in PALETTE.items():
        simple_material(name,color,.88)
    objects = [infill(frame),*street_edges(frame)]
    for obj in objects:
        del obj['sourceCrossings']
        obj['streetReference'] = 'Grange Court between the Library and the Royal Courts of Justice'
        obj['dimensionStatus'] = 'Photo-fit width and edging with retained road grade'
    fit = verify_fit()
    assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in protected.items())
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    eye,target,fov = cameras(frame)['library-walk']
    write(OUT/'audit.json',{
        'version':323,'building':'SITE','destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA,'componentPath':str(COMPONENT.relative_to(ROOT)),
        'componentSha256':sha(COMPONENT),'preExistingApproachFit':old,'fit':fit,
        'scope':manifest['scope'],'limitations':manifest['limitations'],
        'sources':manifest['references'],'sourceHashes':hashes,
        'addedObjects':list(NAMES),'archivedObjects':[],'changedObjects':[],
        'protectedObjectFingerprints':protected,
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name]) for name in PALETTE},
        'replacementMaterialBindings':{obj.name:[material.name for material in obj.data.materials] for obj in objects},
        'gallerySuggestions':[{'code':'CAMPUS','name':'grange-court-library-walk','label':'图书馆旁Grange Court步道',
                               'view':{'position':[eye.x,eye.z,-eye.y],'target':[target.x,target.z,-target.y],'fov':fov}}]
    })
    print('GRANGE_COURT323_BUILT',old,fit,flush=True)


def render_views(objects):
    campus = activate()
    frame = Court()
    scene = bpy.data.scenes.new('Grange Court pavement comparison')
    centre = frame.world(32,0)
    for obj in campus.objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        points = [obj.matrix_world@Vector(v) for v in obj.bound_box]
        if all(min(v[i] for v in points)<centre[i]+60 and max(v[i] for v in points)>centre[i]-60
               for i in (0,1)):
            scene.collection.objects.link(obj)
    camera = bpy.data.objects.new('Grange Court view',bpy.data.cameras.new('Grange Court view'))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.sensor_fit = 'VERTICAL'
    sun = bpy.data.objects.new('Grange Court daylight',bpy.data.lights.new('Grange Court daylight','SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy,sun.data.angle = 2.2,.18
    sun.rotation_euler = Vector((.47,-.32,-1)).to_track_quat('-Z','Y').to_euler()
    world = bpy.data.worlds.new('Grange Court sky')
    scene.world = world
    world.use_nodes = True
    ambient = world.node_tree.nodes['Background']
    ambient.inputs['Color'].default_value = (.70,.76,.84,1)
    ambient.inputs['Strength'].default_value = .68
    bpy.context.window.scene = scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising = 8,True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 1000,700,100
    views = {}
    for name,(eye,target,fov) in cameras(frame).items():
        camera.location = eye
        camera.rotation_euler = (target-eye).to_track_quat('-Z','Y').to_euler()
        camera.data.angle_y = math.radians(fov)
        for phase in ('before','after'):
            for obj in objects:
                obj.hide_render = phase=='before'
            path = OUT / f'{phase}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values()))==4
    return views


def review():
    audit = read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    open_baseline()
    assert lower_counts(Court())==audit['preExistingApproachFit']
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(NAMES)
        loaded.objects = list(NAMES)
    for obj in loaded.objects:
        for index, name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index] = bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    for name,digest in audit['protectedObjectFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name])==digest
    for name,digest in audit['newMaterialGraphs'].items():
        assert material_fingerprint(bpy.data.materials[name])==digest
    assert verify_fit()==audit['fit']
    views = render_views(loaded.objects)
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-grange-court-north-reopen','baselineSha256':BASE_SHA,
        'componentSha256':audit['componentSha256'],'freshBlenderProcess':True,'fit':audit['fit'],'views':views,
    })
    print('GRANGE_COURT323_REOPENED',flush=True)


if __name__=='__main__':
    (review if COMPONENT.exists() else build)()

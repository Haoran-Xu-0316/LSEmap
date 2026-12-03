"""Reconnect the photographed upper Grange Court paving to Centre Building."""

import math
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_park_boundary211 import FenceBatch
from refine_portsmouth_exterior207 import material_fingerprint


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'result/blender/v329-verified/LSE_campus_detailed_v329.blend'
BASE_SHA = '755964a4320bd2621ee4df37b4c5ae7edb844732b6968102560ddb098f63fbb7'
OUT = ROOT/'result/blender/clements-connection330'
COMPONENT = OUT/'component.blend'
REFERENCES = ROOT/'data/collections/clements-connection330/sources.json'
COLLECTION = '00_SITE'
PREFIX = 'SITE330_Clements_Inn_'
PAVING, GATE, TACTILE, DRAIN = [PREFIX+part for part in ('upper_crossing_granite', 'upper_open_iron_gate',
                                                        'upper_tactile_bars', 'passage_glass_side_drain')]
PASSAGE = 'CBG320_east_passage_connected_granite_infill'
SILL = 'CBG203_ROOF_CBG204_OFFICE_retained_CBG203_WING_retained_CBG202_CBG_NEXT_office_retained_CBG_D5_V17_sill_front_fascia'
DATUM = 'SITE216_Expanded_flat_map_datum'
PROTECTED = (PASSAGE, SILL, DATUM, 'SITE316_Grange_Court_paving_and_access_covers',
             'SITE316_Grange_Court_iron_railing', 'STREET227_Asphalt_clipped_beneath_retained_stone',
             'SITE325_Clements_Inn_asphalt_cycle_edge', 'PAN_FORECOURT256_stone_planter_seating')
GRADE, EPSILON, SILL_TOP = .024, .00005, .035
START, END, HALF_BAND = 8.025, 11.0, 1.43
GATE_S, POST_SIZE, POST_HEIGHT = 8.21, .065, 1.55
DRAIN_START, DRAIN_END, DRAIN_L = 20.7, 27.16, 1.885
DRAIN_PITCH = .064
DOWN = Vector((0, 0, -1))


class CrossingFrame:
    def __init__(self):
        self.survey = read(REFERENCES)['survey']
        self.bottom, self.axis = (Vector(self.survey[key]) for key in ('bottom','axis'))
        self.left = Vector((-self.axis.y, self.axis.x))
        assert 0 < START-self.survey['lastRiserStation'] < .001

    def world(self, station, offset, height):
        point = self.bottom + station*self.axis + offset*self.left
        return Vector((point.x, point.y, height))


def campus():
    scene = bpy.data.scenes['00_CAMPUS_COMPLETE']
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene, bpy.context.evaluated_depsgraph_get()


def local(frame, point):
    delta = point.xy-frame.bottom
    return delta.dot(frame.axis), delta.dot(frame.left), point.z


def polygon_area(points):
    return sum(a.x*b.y-a.y*b.x for a,b in zip(points,points[1:]+points[:1]))/2


def inside(point, polygon):
    x,y = point
    return bool(sum((a.y>y)!=(b.y>y) and x<a.x+(b.x-a.x)*(y-a.y)/(b.y-a.y)
                    for a,b in zip(polygon,polygon[1:]+polygon[:1]))%2)


def clipped_paving(frame, bounds):
    ground = bpy.data.collections[COLLECTION].all_objects
    for obj in (*ground,bpy.data.objects[PASSAGE]):
        if obj.type!='MESH' or obj.hide_render or obj.hide_get():
            continue
        corners = [local(frame,obj.matrix_world@Vector(point)) for point in obj.bound_box]
        if max(p[2] for p in corners)<GRADE-.003 or min(p[2] for p in corners)>.053:
            continue
        if any(max((p[d]-border)*sign for p in corners)<0 for d,border,sign in bounds):
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        vertices = [local(frame,obj.matrix_world@vertex.co) for vertex in mesh.vertices]
        for triangle in mesh.loop_triangles:
            points = [vertices[v] for v in triangle.vertices]
            if not all(GRADE-.003 < p[2] < .053 for p in points):
                continue
            polygon = [Vector(point[:2]) for point in points]
            for d,border,sign in bounds:
                clipped = []
                for a,b in zip(polygon,polygon[1:]+polygon[:1]):
                    fa,fb = (a[d]-border)*sign,(b[d]-border)*sign
                    if (fa>=0)!=(fb>=0):
                        clipped.append(a.lerp(b,fa/(fa-fb)))
                    if fb>=0:
                        clipped.append(b)
                polygon = clipped
            if abs(polygon_area(polygon))>1e-9:
                yield polygon


class SurfaceMesh:
    def __init__(self, frame):
        self.frame = frame
        self.vertices,self.faces,self.slots = [],[],[]

    def points(self, coordinates):
        start = len(self.vertices)
        self.vertices.extend(self.frame.world(*point) for point in coordinates)
        return range(start,len(self.vertices))

    def polygon(self, indices, slot=0):
        self.faces.append(tuple(indices))
        self.slots.append(slot)

    def rectangle(self, s0,s1,l0,l1,z,slot=0):
        self.polygon(self.points(((s0,l0,z),(s1,l0,z),(s1,l1,z),(s0,l1,z))),slot)

    def object(self, name, materials):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices,[],self.faces)
        for material in materials:
            mesh.materials.append(material)
        uv = mesh.uv_layers.new(name='MetricUV')
        for face,slot in zip(mesh.polygons,self.slots,strict=True):
            face.material_index = slot
            for index in face.loop_indices:
                uv.data[index].uv = mesh.vertices[mesh.loops[index].vertex_index].co.xy
        mesh.update()
        obj = bpy.data.objects.new(name,mesh)
        bpy.data.collections[COLLECTION].objects.link(obj)
        return obj


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE), load_ui=False)
    campus()


def upper_infill(frame):
    bounds = ((0, START, 1), (0, END, -1), (1, -HALF_BAND, 1), (1, HALF_BAND, -1))
    outline = [Vector(point) for point in ((START,-HALF_BAND),(END,-HALF_BAND),(END,HALF_BAND),(START,HALF_BAND))]
    occupied = list(clipped_paving(frame,bounds))
    vertices, faces = [], []
    for polygon in (outline, *occupied):
        faces.append(tuple(range(len(vertices), len(vertices)+len(polygon))))
        vertices.extend(polygon if polygon_area(polygon) > 0 else reversed(polygon))
    vertices, _, faces, *_ = delaunay_2d_cdt(vertices, [], faces, 0, .000005)
    selected = []
    for face in faces:
        triangle = [vertices[i] for i in face]
        a, b, c = map(tuple, triangle)
        area = ((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))/2
        centre = sum(triangle, Vector((0, 0)))/3
        # Reject float-coordinate slivers at the edges of the old coplanar layers.
        if abs(area) > .00002 and inside(centre, outline) and not any(inside(centre, p) for p in occupied):
            selected.append(triangle if area > 0 else triangle[::-1])
    assert selected
    return selected


def floor_sampler(frame):
    scene, deps = campus()

    def sample(s, l):
        hit, point, normal, _, obj, _ = scene.ray_cast(deps, frame.world(s,l,.110), DOWN, distance=.185)
        assert hit and normal.z > .98, (s,l,obj.name if hit else None)
        return obj.name, point.z
    return sample


def route_probes():
    return [(round(START+.018+i*.072, 5), j*.146) for i in range(42) for j in range(-8,9)
            if START+.018+i*.072 < END-.02]


def drain_probes():
    for i in range(27):
        station = DRAIN_START+.084+(DRAIN_END-DRAIN_START-.168)*i/26
        for offset in (DRAIN_L-.041,DRAIN_L,DRAIN_L+.041):
            yield station,offset


def baseline_qualification(frame, triangles):
    floor = floor_sampler(frame)
    lower = [floor(s,l)[1] for s in (-3.,-1.6,-.45) for l in (-.6,0.,.6)]
    upper = [floor(s,l)[1] for s in (8.42,8.83,9.45) for l in (-.42,.35,.73)]
    assert max(abs(z-GRADE) for z in (*lower,*upper)) < EPSILON
    for triangle in triangles:
        for weights in ((1/3,1/3,1/3),(.56,.22,.22),(.22,.56,.22),(.22,.22,.56)):
            s,l = sum((p*w for p,w in zip(triangle,weights,strict=True)),Vector((0,0)))
            name,z = floor(s,l)
            assert name == DATUM and abs(z+.05) < EPSILON, (name,z,s,l)
    profile = [floor(s,l) for s,l in route_probes()]
    bare = sum(name == DATUM for name,_ in profile)
    assert bare
    drain_floors = [floor(s,l) for s,l in drain_probes()]
    assert all(name != DATUM and abs(z-GRADE)<EPSILON for name,z in drain_floors)
    low, high = frame.survey['approachBandMediansODN']
    return {'lowerModelGradeM':round(lower[0],5), 'upperModelGradeM':round(upper[0],5),
            'realLandingThresholdsSet':False, 'lowerFlightAndLiftInstalled':False,
            'terrainBandContrastM':round(high-low,4), 'existingRouteBareDatumProbes':bare,
            'patchInteriorBareDatumProbes':len(triangles)*4,'drainOriginalSupportProbes':len(drain_floors),
            'existingSillProbes':sum(name==SILL and abs(z-SILL_TOP)<EPSILON for name,z in profile)}


def build_geometry(frame, triangles):
    mesh = SurfaceMesh(frame)
    vertices = {}
    for triangle in triangles:
        face = []
        for s,l in triangle:
            if (s,l) not in vertices:
                vertices[s,l], = mesh.points(((s,l,GRADE),))
            face.append(vertices[s,l])
        mesh.polygon(face)
    stone = mesh.object(PAVING, [bpy.data.materials['SITE213_SITE_V47_slab_footway_courses']])
    for loop in stone.data.loops:
        stone.data.uv_layers.active.data[loop.index].uv = local(frame,stone.data.vertices[loop.vertex_index].co)[:2]

    gate, markers = FenceBatch(GATE), FenceBatch(TACTILE)
    through = frame.axis.to_3d()
    clear = frame.survey['clearGateWidthM']
    for side in (-1, 1):
        edge = side*(clear/2+POST_SIZE/2)
        gate.box(frame.world(GATE_S,edge,GRADE+POST_HEIGHT/2), (POST_SIZE,POST_SIZE,POST_HEIGHT), through)
        leaf = edge+side*.026
        for station in (GATE_S+.085,GATE_S+1.15):
            gate.box(frame.world(station,leaf,GRADE+.8),(.033,.033,1.31),through)
        for height in (.17,.39,1.455):
            gate.box(frame.world(GATE_S+.625,leaf,GRADE+height),(1.08,.035,.039),through)
        for i in range(1,10):
            gate.box(frame.world(GATE_S+.085+.1065*i,leaf,GRADE+.8),(.015,.018,1.28),through)
    for offset in (-.78,0.,.78):
        for index in range(11):
            markers.box(frame.world(8.365+.055*index,offset,GRADE+.0025),(.017,.709,.005),through)
    collection = bpy.data.collections[COLLECTION]
    iron = gate.finish(bpy.data.materials['SITE_V47_iron'], collection)
    tactile = markers.finish(bpy.data.materials['SITE325_Clements_Inn_cycle_stand_satin_steel'], collection)
    for obj in (iron,tactile):
        del obj['sourceOsmWay']
        obj['dimensionStatus'] = 'AccessAble upper gate survey and photographic fittings, with cross sections estimated.'

    drain = SurfaceMesh(frame)
    left,right = DRAIN_L-.0625,DRAIN_L+.0625
    drain.rectangle(DRAIN_START,DRAIN_END,left,right,GRADE+.0013)
    for low,high in ((left,left+.011),(right-.011,right)):
        drain.rectangle(DRAIN_START,DRAIN_END,low,high,GRADE+.004,1)
    count = round((DRAIN_END-DRAIN_START)/DRAIN_PITCH)
    pitch = (DRAIN_END-DRAIN_START)/count
    for i in range(count):
        s = DRAIN_START+pitch*i
        drain.rectangle(s+.012,s+.04,left+.011,right-.011,GRADE+.004,1)
    grate = drain.object(DRAIN,[bpy.data.materials[name] for name in ('SITE325_Clements_Inn_drain_slot_dark',
                                                                      'SITE325_Clements_Inn_drain_cast_metal')])
    return [stone,iron,tactile,grate]


def verify_fit():
    frame = CrossingFrame()
    floor = floor_sampler(frame)
    checked = route_probes()
    sill = 0
    for s,l in checked:
        name,z = floor(s,l)
        if name == SILL:
            assert abs(z-SILL_TOP) < EPSILON, (s,l,z)
            sill += 1
        else:
            assert name != DATUM and GRADE-EPSILON <= z <= GRADE+.0051, (s,l,name,z)
    scene,deps = campus()
    clear_probes = 0
    for l in (-1.193,-.92,-.53,-.16,0.,.45,.89,1.193):
        for height in (.18,.71,1.43):
            hit = scene.ray_cast(deps,frame.world(GATE_S-.09,l,GRADE+height),frame.axis.to_3d(),distance=1.)
            assert not hit[0], (l,height,hit[4].name if hit[0] else None)
            clear_probes += 1
    gate = bpy.data.objects[GATE]
    posts = []
    for sign in (-1,1):
        hit,point,*_ = gate.ray_cast(frame.world(GATE_S,0.,GRADE+.71),frame.left.to_3d()*sign)
        assert hit
        posts.append(local(frame,point)[1])
    width = posts[1]-posts[0]
    assert abs(width-frame.survey['clearGateWidthM']) < .00002
    drain_count = 0
    for s,l in drain_probes():
        name,z = floor(s,l)
        assert name == DRAIN and GRADE+.001 < z < GRADE+.0042, (name,z,s,l)
        drain_count += 1
    area = sum(p.area for p in bpy.data.objects[PAVING].data.polygons)
    triangles = sum(len(p.vertices)-2 for name in (PAVING,GATE,TACTILE,DRAIN) for p in bpy.data.objects[name].data.polygons)
    assert .05 < area < (END-START)*2*HALF_BAND and triangles < 1800
    return {'newGraniteSquareMetres':round(area,6), 'continuousUpperPavementProbes':len(checked),
            'gateClearMetres':round(width,5), 'openGateBodyProbes':clear_probes,
            'existingSillProbes':sill, 'drainRunMetres':round(DRAIN_END-DRAIN_START,2),
            'drainSurfaceProbes':drain_count, 'addedTriangles':triangles,'newImageTextures':0}


def camera_specs(frame):
    result = {}
    for name,eye,aim,fov in (('upper-crossing',(6.30,-.02,2.28),(10.85,-.24,.15),57),
                              ('passage-drain',(19.32,-1.20,1.56),(24.53,1.04,.165),54)):
        a,b = frame.world(*eye),frame.world(*aim)
        result[name] = {'blenderPosition':list(a),'blenderTarget':list(b),'position':[a.x,a.z,-a.y],
                        'target':[b.x,b.z,-b.y],'fov':fov}
    return result


def build():
    assert not COMPONENT.exists()
    open_base()
    frame = CrossingFrame()
    faces = upper_infill(frame)
    baseline = baseline_qualification(frame,faces)
    protected = {name:object_fingerprint(bpy.data.objects[name]) for name in PROTECTED}
    objects = build_geometry(frame,faces)
    fit = verify_fit()
    assert fit['existingSillProbes'] == baseline['existingSillProbes']
    assert all(object_fingerprint(bpy.data.objects[name])==value for name,value in protected.items())
    cameras = camera_specs(frame)
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    write(OUT/'audit.json',{'version':330, 'building':'SITE', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA, 'componentPath':str(COMPONENT.relative_to(ROOT)), 'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in objects], 'archivedObjects':[], 'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects}, 'protectedFingerprints':protected,
        'newMaterialGraphs':{},'reusedMaterialGraphs':{m.name:material_fingerprint(m) for o in objects for m in o.data.materials},
        'replacementMaterialBindings':{obj.name:[m.name for m in obj.data.materials] for obj in objects},
        'sourceHashes':{str(REFERENCES.relative_to(ROOT)):sha(REFERENCES)},'sources':read(REFERENCES)['references'],
        'baselineQualification':baseline,'fit':fit,'camera':cameras['upper-crossing'],'cameras':cameras,
        'scope':'Upper Grange Court crossing into the Centre Building passage, retaining existing paving and grade.',
        'limitations':['The cut to the lower road and through-lift thresholds require coordinated spot levels. The current grade is used only in the accepted upper crossing.',
                       'The 2.40 m gate opening is surveyed; leaf sections, tactile positions and drain footprint are photo estimates.'],
        'gallerySuggestions':[{'code':'CAMPUS','name':'clements-inn-upper-crossing','label':'Grange Court上平台与Centre Building步道',
            'view':{key:cameras['upper-crossing'][key] for key in ('position','target','fov')}}]})
    print('CLEMENTS330_BUILT',fit,baseline,flush=True)


def render_comparisons(objects, cameras):
    source,_ = campus()
    scene = bpy.data.scenes.new('Upper Grange Court comparison')
    for obj in source.objects:
        if obj.type != 'MESH' or obj.hide_get() or obj.hide_render:
            continue
        corners = [obj.matrix_world@Vector(point) for point in obj.bound_box]
        if any(all(min(p[i] for p in corners)<spec['blenderTarget'][i]+22 and
                   max(p[i] for p in corners)>spec['blenderTarget'][i]-22 for i in (0,1)) for spec in cameras.values()):
            scene.collection.objects.link(obj)
    lens = bpy.data.cameras.new('Upper crossing lens')
    camera = bpy.data.objects.new('Upper crossing view',lens)
    scene.collection.objects.link(camera)
    scene.camera = camera
    lens.sensor_fit = 'VERTICAL'
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = 'BOTH'
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 1080,800,100
    scene.render.image_settings.file_format = 'PNG'
    bpy.context.window.scene = scene
    views = {}
    for name,spec in cameras.items():
        camera.location = spec['blenderPosition']
        camera.rotation_euler = (Vector(spec['blenderTarget'])-camera.location).to_track_quat('-Z','Y').to_euler()
        lens.angle_y = math.radians(spec['fov'])
        for state in ('before','after'):
            for obj in objects:
                obj.hide_render = state=='before'
            path = OUT/f'{state}-{name}.png'
            scene.render.filepath = str(path)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            views[str(path.relative_to(ROOT))] = sha(path)
    assert len(set(views.values())) == 4
    return views


def review():
    audit = read(OUT/'audit.json')
    assert audit['componentSha256']==sha(COMPONENT) and audit['baselineSha256']==BASE_SHA
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    open_base()
    frame = CrossingFrame()
    assert baseline_qualification(frame,upper_infill(frame))==audit['baselineQualification']
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(audit['addedObjects'])
        loaded.objects = list(audit['addedObjects'])
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        for i,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i] = bpy.data.materials[name]
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    for name,digest in audit['protectedFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name])==digest
    assert all(material_fingerprint(bpy.data.materials[name])==digest for name,digest in audit['reusedMaterialGraphs'].items())
    fit = verify_fit()
    assert fit==audit['fit']
    views = render_comparisons(loaded.objects,audit['cameras'])
    write(OUT/'fresh-process-verification.json',{'status':'passed-clements-upper-crossing-reopen','freshBlenderProcess':True,
        'componentSha256':sha(COMPONENT),'baselineSha256':BASE_SHA,'baselineQualification':audit['baselineQualification'],
        'fit':fit,'views':views})
    print('CLEMENTS330_REOPEN',fit,flush=True)

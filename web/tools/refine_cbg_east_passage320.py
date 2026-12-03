"""Open the photographed Centre Building passage from Grange Court to the square."""

import math
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_clements_steps319 import StairFrame, SolidBatch, ROUTE
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_portsmouth_exterior207 import material_fingerprint
from refine_sheffield_realm315 import spatial_area, split


ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v319-verified/LSE_campus_detailed_v319.blend'
BASE_SHA = '338e37d70d6221e48259324d8b65e29feb11ac9d60d3e170f2879d715ac1052b'
OUT = ROOT / 'result/blender/cbg-east-passage320'
COMPONENT = OUT / 'component.blend'
COLLECTION = 'CBG_EXTERIOR'
SCENE = '00_CAMPUS_COMPLETE'
CBG_COURT_PLAN = ROOT / 'result/blender/cbg-ground206/paving-plan.json'
PREFIX = 'CBG320_east_passage_'
MIN_AREA = 1.e-8
GRADE, SOFFIT = .024, 3.854
SQUARE_GRADE = .05
PORTAL_RIGHT, PORTAL_LEFT = -1.88, 2.06
INNER_START, INNER_END = 10.32, 27.76
PAVING_START, PAVING_END = 8.42, 29.38
NEAR, FAR = (9.29, 10.88), (26.94, 28.75)
FLOOR_MIN, HEADER = -.045, 3.873
GLASS = 'curtain_with_door_apertures'
FLOOR_BEAM = 'CBG_D_external_floor_beams'
TRIM = {
    'glazing_seal', 'reveal_bead', 'folded_jamb_return', 'window_mullions',
    'vision_transoms', 'head_flashing', 'metal_sill_channel', 'cap_shadow_joint',
}
EVIDENCE = (
    ROOT / 'result/blender/clements-landing317/reference-fit.json',
    ROOT / 'result/blender/clements-steps319/fresh-process-verification.json',
    ROOT / 'data/collections/cbg-structure223/ground-plan-rshp.jpg',
    ROOT / 'result/blender/clements-steps319/reference/upper-ramp.jpg',
    ROOT / 'result/blender/clements-steps319/reference/flight-exit.jpg',
    OUT / 'courtyard-approach.jpg',
)
UP = Vector((0, 0, 1))


def campus():
    scene = bpy.data.scenes[SCENE]
    bpy.context.window.scene = scene
    bpy.context.view_layer.update()
    return scene, bpy.context.evaluated_depsgraph_get()


def local(frame, point):
    delta = point.xy-frame.bottom
    return (delta.dot(frame.axis), delta.dot(frame.left), point.z)


def suffix(name):
    return next((key for key in sorted(TRIM | {GLASS, FLOOR_BEAM}) if name.endswith(key)), None)


def slice_volume(polygon, limits):
    """Keep the exterior fragments and the bit to remove inside a convex prism."""
    outside = []
    for dim, limit, sign in limits:
        polygon, fragment = split(polygon, dim, limit, sign)
        if spatial_area([p[:3] for p in polygon]) <= MIN_AREA:
            return None, []
        if spatial_area([p[:3] for p in fragment]) > MIN_AREA:
            outside.append(fragment)
    return polygon, outside


def volumes(floor_only=False):
    for start, end in (NEAR,FAR):
        yield ((0,start,1),(0,end,-1),(1,PORTAL_RIGHT,1),(1,PORTAL_LEFT,-1),
               (2,FLOOR_MIN,1),(2,.66 if floor_only else HEADER,-1))


def clipped_batch(source, frame):
    key = suffix(source.name)
    assert key and not source.modifiers and source.type=='MESH', source.name
    mesh = source.data
    layers = list(mesh.uv_layers)
    source_points = [local(frame,source.matrix_world @ v.co) for v in mesh.vertices]
    inverse = source.matrix_world.inverted()
    vertices, faces, slots, face_uvs, smooth = [v.co.copy() for v in mesh.vertices], [], [], [], []
    retained, touched, removed = 0, 0, 0.
    for face in mesh.polygons:
        indices = list(face.vertices)
        uvs = [tuple(c for layer in layers for c in layer.data[i].uv) for i in face.loop_indices]
        original = [source_points[i]+uv for i,uv in zip(indices,uvs)]
        pieces, altered = [original], False
        for limits in volumes(key==FLOOR_BEAM):
            fragments = []
            for piece in pieces:
                # Most faces belong to windows elsewhere or the higher floors.
                if any(max((p[axis]-bound)*sign for p in piece) < 0 for axis,bound,sign in limits):
                    fragments.append(piece)
                    continue
                cut, outside = slice_volume(piece,limits)
                if cut:
                    removed += spatial_area([p[:3] for p in cut])
                    fragments.extend(outside)
                    altered = True
                else:
                    fragments.append(piece)
            pieces = fragments
        retained += not altered
        touched += altered
        for piece in pieces:
            if altered:
                start = len(vertices)
                vertices.extend(inverse @ frame.world(*p[:3]) for p in piece)
                faces.append(tuple(range(start,start+len(piece))))
            else:
                faces.append(indices)
            slots.append(face.material_index)
            face_uvs.append([p[3:] for p in piece])
            smooth.append(face.use_smooth)
    if not touched:
        return None, None

    name = PREFIX+'open_'+key
    if bpy.data.objects.get(name):
        name = f'{name}_{source.name.rsplit("_",1)[-1]}'
    assert not bpy.data.objects.get(name), name
    output = bpy.data.meshes.new(name)
    output.from_pydata(vertices, [], faces)
    for material in mesh.materials:
        output.materials.append(material)
    for face, slot, status in zip(output.polygons,slots,smooth,strict=True):
        face.material_index, face.use_smooth = slot,status
    for i,old in enumerate(layers):
        uv = output.uv_layers.new(name=old.name)
        for face,values in zip(output.polygons,face_uvs,strict=True):
            for index,coords in zip(face.loop_indices,values,strict=True):
                uv.data[index].uv = coords[2*i:2*i+2]
    if layers:
        output.uv_layers.active_index = mesh.uv_layers.active_index
    output.update()
    obj = bpy.data.objects.new(name,output)
    obj.matrix_world = source.matrix_world.copy()
    obj['originalObject'] = source.name
    obj['webGeometrySource'] = source.get('webGeometrySource',source.name)
    bpy.data.collections[COLLECTION].objects.link(obj)
    stat = {'originalFaces':len(mesh.polygons), 'retainedFaces':retained,
            'editedFaces':touched,'removedAreaM2':round(removed,4)}
    return obj,stat


def polygon_area(points):
    return sum(a.cross(b) for a,b in zip(points,points[1:]+points[:1]))*.5


def grade_surfaces(frame, bounds):
    """Only new pavers occupy gaps between existing co-level paving surfaces."""
    collection = bpy.data.collections['00_SITE']
    for obj in collection.all_objects:
        if obj.type!='MESH' or obj.hide_render or obj.hide_get():
            continue
        corners = [local(frame,obj.matrix_world@Vector(v)) for v in obj.bound_box]
        if max(p[2] for p in corners)<GRADE-.003 or min(p[2] for p in corners)>SQUARE_GRADE+.003:
            continue
        if any(max((p[d]-v)*n for p in corners)<0 for d,v,n in bounds):
            continue
        mesh = obj.data
        mesh.calc_loop_triangles()
        vertices = [local(frame,obj.matrix_world@v.co) for v in mesh.vertices]
        for tri in mesh.loop_triangles:
            src = [vertices[i] for i in tri.vertices]
            if not all(GRADE-.003 < p[2] < SQUARE_GRADE+.003 for p in src):
                continue
            inside,_ = slice_volume(src,bounds)
            if inside:
                yield [Vector(point[:2]) for point in inside]


def inside(point,polygon):
    x,y = point
    return bool(sum((a.y>y)!=(b.y>y) and x < a.x+(b.x-a.x)*(y-a.y)/(b.y-a.y)
                    for a,b in zip(polygon,polygon[1:]+polygon[:1]))%2)


def mesh_object(name, points, faces, material, uvs=None):
    mesh = bpy.data.meshes.new(PREFIX+name)
    mesh.from_pydata(points,[],faces)
    mesh.materials.append(material)
    if uvs:
        uv = mesh.uv_layers.new(name='MetricUV')
        for loop in mesh.loops:
            uv.data[loop.index].uv = uvs[loop.vertex_index]
    mesh.update()
    obj = bpy.data.objects.new(PREFIX+name,mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def paving(frame):
    bounds = ((0,PAVING_START,1),(0,PAVING_END,-1),(1,PORTAL_RIGHT,1),(1,PORTAL_LEFT,-1))
    outline = list(map(Vector,((PAVING_START,PORTAL_RIGHT),(PAVING_END,PORTAL_RIGHT),
                              (PAVING_END,PORTAL_LEFT),(PAVING_START,PORTAL_LEFT))))
    existing = list(grade_surfaces(frame,bounds))
    points, faces = [], []
    for polygon in (outline,*existing):
        faces.append(tuple(range(len(points),len(points)+len(polygon))))
        points.extend(polygon if polygon_area(polygon)>0 else reversed(polygon))
    points, _, faces, *_ = delaunay_2d_cdt(points,[],faces,0,.000015)
    selected = []
    for face in faces:
        poly = [points[i] for i in face]
        center = sum(poly,Vector((0,0)))/len(poly)
        if abs(polygon_area(poly))>.000002 and inside(center,outline) and not any(inside(center,p) for p in existing):
            selected.append(face if polygon_area(poly)>0 else tuple(reversed(face)))
    used = sorted({i for face in selected for i in face})
    indices = {old:new for new,old in enumerate(used)}
    material = bpy.data.objects['SITE316_Grange_Court_paving_and_access_covers'].data.materials[0]
    return mesh_object('connected_granite_infill',[frame.world(*points[i],GRADE) for i in used],
                       [tuple(indices[i] for i in f) for f in selected],material,[points[i] for i in used])


def matte_finish(name, rgb, roughness, metallic=0):
    material = bpy.data.materials.new(PREFIX+name)
    material.diffuse_color = (*rgb,1)
    material.use_nodes = True
    shader = material.node_tree.nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*rgb,1)
    shader.inputs['Roughness'].default_value,shader.inputs['Metallic'].default_value = roughness,metallic
    return material


def lining(frame, glass):
    """Draw the published red underside, grey service wall and glazed return."""
    charcoal = matte_finish('charcoal_reveals',(.039,.044,.047),.55,.37)
    soffit = matte_finish('deep_red_soffit',(.214,.027,.050),.49,.10)
    steel = matte_finish('rail_satin_steel',(.33,.35,.35),.34,.49)
    oak = matte_finish('rail_timber',(.33,.18,.08),.59)
    panels, frames, louvres, legs, grip = (SolidBatch(frame) for _ in range(5))
    # Narrow express joints separate the three strips of red overhead panels.
    station = [INNER_START+(INNER_END-INNER_START)*i/9 for i in range(10)]
    lateral = [PORTAL_RIGHT+(PORTAL_LEFT-PORTAL_RIGHT)*i/3 for i in range(4)]
    for a,b in zip(station,station[1:]):
        for l,r in zip(lateral,lateral[1:]):
            panels.box(a+.008,b-.008,l+.007,r-.007,SOFFIT,SOFFIT+.031)
    for pos in (INNER_START+.14,INNER_END-.17):
        frames.box(pos,pos+.054,PORTAL_RIGHT,PORTAL_LEFT,SOFFIT-.014,SOFFIT+.019)

    glass_vertices, glass_faces, glass_uvs = [], [], []
    for l,start in ((PORTAL_RIGHT,INNER_START+.15),(PORTAL_LEFT,15.73)):
        bay_count = math.ceil((INNER_END-start)/1.62)
        span = (INNER_END-start)/bay_count
        for i in range(bay_count):
            a,b = start+i*span,start+(i+1)*span
            side = -1 if l==PORTAL_RIGHT else 1
            points = ((a+.038,GRADE+.18),(b-.038,GRADE+.18),(b-.038,SOFFIT-.02),(a+.038,SOFFIT-.02))
            k = len(glass_vertices)
            glass_faces.append(tuple(k+i for i in ((3,2,1,0) if side<0 else (0,1,2,3))))
            glass_uvs.extend(points)
            glass_vertices.extend(frame.world(s,l+side*.018,z) for s,z in points)
            frames.box(a-.026,a+.026,l-.018,l+.018,GRADE+.11,SOFFIT)
        frames.box(start,INNER_END,l-.022,l+.022,GRADE+.09,GRADE+.18)
        frames.box(INNER_END-.026,INNER_END+.026,l-.018,l+.018,GRADE+.11,SOFFIT)
    for i in range(22):
        z = GRADE+.16+i*.15
        louvres.box(INNER_START+.12,15.73,PORTAL_LEFT-.008,PORTAL_LEFT+.11,z,z+.065)
    frames.box(INNER_START+.12,15.73,PORTAL_LEFT,PORTAL_LEFT+.085,GRADE+.07,GRADE+.16)
    for s in (11.37,12.87,14.34):
        legs.beam((s,.19,GRADE),(s,.19,GRADE+.89),.035,.035)
    grip.beam((11.14,.19,GRADE+.91),(14.57,.19,GRADE+.91),.062,.053)
    parts = [(panels,'red_panel_soffit',soffit),(frames,'side_glazing_frames',charcoal),
             (louvres,'left_service_louvres',charcoal),(legs,'central_rail_posts',steel),
             (grip,'central_timber_handrail',oak)]
    return [mesh_object(name,part.vertices,part.faces,material) for part,name,material in parts]+[
            mesh_object('glazed_side_returns',glass_vertices,glass_faces,glass,glass_uvs)]


def cast(scene,graph,frame,point,direction,distance):
    return scene.ray_cast(graph,frame.world(*point),direction,distance=distance)


def blocked_probes():
    scene,graph = campus()
    frame = StairFrame()
    tests = []
    for s,sign,distance in ((8.47,1,21.0),(29.24,-1,20.5)):
        direction = sign*frame.axis.to_3d()
        # Sample every 20 mm so slim glazing beads cannot hide between probes.
        # The upper end of this strip clears the surviving steel column flange.
        for index in range(184):
            offset = -1.80 + index*.02
            for z in (.114,.414,1.15,1.67,2.78,3.60,3.76,3.79):
                tests.append(cast(scene,graph,frame,(s,offset,z),direction,distance))
    return tests


def verify_fit():
    scene,graph = campus()
    frame = StairFrame()
    checks = blocked_probes()
    blocked = [h for h in checks if h[0]]
    for hit in blocked:
        station,offset,z = local(frame,hit[1])
        assert (hit[4].name==PREFIX+'central_rail_posts' and 11.3<station<14.4 and
                abs(offset-.19)<.02 and z<.92), (hit[4].name,station,offset,z)
    grade_samples = []
    for s in (8.65,9.2,9.85,10.39,11.16,12.1,13.35,14.51,15.5,16.8,18.0,19.6,
              21.05,22.5,24.0,25.4,26.82,27.81,28.7,29.13):
        for l in (-1.52,-.70,0,.74,1.66):
            hit = cast(scene,graph,frame,(s,l,.122),-UP,.25)
            assert hit[0] and hit[2].z>.98 and GRADE-.003<hit[1].z<SQUARE_GRADE+.003, (s,l,hit[4].name if hit[0] else None,hit[1].z)
            grade_samples.append(round(hit[1].z,5))
    widths, heights = [], []
    for s in (11.1,13.1,15.46,17.0,19.1,21.2,23.1,25.24,26.98):
        bounds = []
        for side in (-1,1):
            hit = cast(scene,graph,frame,(s,0,1.264),side*frame.left.to_3d(),2.50)
            assert hit[0] and hit[4].name.startswith(PREFIX), (s,side,hit[4])
            bounds.append(abs(local(frame,hit[1])[1]))
        widths.append(sum(bounds))
        ceiling = cast(scene,graph,frame,(s,0,.140),UP,4.20)
        assert ceiling[0] and ceiling[4].name.startswith(PREFIX), (s,ceiling[4])
        heights.append(ceiling[1].z-GRADE)
    area = sum(p.area for p in bpy.data.objects[PREFIX+'connected_granite_infill'].data.polygons)
    assert 10<area<85, area
    return {'clearThroughProbes':len(checks)-len(blocked),'throughProbes':len(checks),
            'handrailPostProbes':len(blocked),'continuousProbeStripWidthM':3.66,
            'supportedSurfaceProbes':len(grade_samples),
            'nativePavementRangeM':[min(grade_samples),max(grade_samples)],
            'pavingAreaM2':round(area,4),'measuredNativeWidthRangeM':[round(min(widths),3),round(max(widths),3)],
            'measuredNativeHeadroomM':round(min(heights),3),'measuredStations':len(widths),
            'coveredPassageLengthM':round(INNER_END-INNER_START,3),'stepsIntegrated':False,
            'estimatedUnresolvedStairRiseM':1.80}


def adjacent_thresholds():
    scene, graph = campus()
    threshold = next(obj for obj in bpy.data.collections[COLLECTION].objects
                     if obj.name.endswith('entry_thresholds') and not obj.hide_render)
    tops = [threshold.matrix_world@face.center for face in threshold.data.polygons
            if face.normal.z>.98]
    approaches = []
    for row in read(CBG_COURT_PLAN)['thresholdApproaches']:
        probe = Vector((*row['point'],.17))
        top = min(tops,key=lambda point:(probe.xy-point.xy).length_squared)
        ground = scene.ray_cast(graph,probe,-UP,distance=.32)
        assert ground[0] and ground[4].name=='SITE206_CBG_square_stone_courses'
        assert abs(top.z-row['thresholdZ'])<1.e-5 and (probe.xy-top.xy).length<.75
        approaches.append({'point':list(probe.xy),'thresholdTopM':round(top.z,3),
                           'pavedApproachM':round(ground[1].z,3),'differenceM':round(top.z-ground[1].z,3)})
    assert len(approaches)==len(tops)==2
    return {'thresholdObject':threshold.name,'proofPlanSha256':sha(CBG_COURT_PLAN),
            'approaches':approaches}


def view(frame,reverse=False):
    eye = (30.25,.39,1.89) if reverse else (7.2,.10,1.76)
    target = (15.00,.10,1.63) if reverse else (19.00,.14,1.64)
    position,target = frame.world(*eye),frame.world(*target)
    return {'blenderPosition':list(position),'blenderTarget':list(target),
            'position':[position.x,position.z,-position.y],'target':[target.x,target.z,-target.y],'fov':43}


def assemble():
    collection = bpy.data.collections[COLLECTION]
    frame = StairFrame()
    items, archived, clip_report, retained = [], [], {}, {}
    glass = next(obj.data.materials[0] for obj in collection.objects if suffix(obj.name)==GLASS and not obj.hide_render)
    for source in sorted(collection.objects,key=lambda obj:obj.name):
        if source.hide_render:
            continue
        if suffix(source.name):
            replacement,stat = clipped_batch(source,frame)
            if replacement:
                archived.append(source)
                clip_report[source.name] = stat
                items.append(replacement)
                continue
        retained[source.name] = object_fingerprint(source)
    assert len(archived)>=5 and any(suffix(o.name)==FLOOR_BEAM for o in archived)
    items.append(paving(frame))
    items.extend(lining(frame,glass))
    for obj in archived:
        obj.hide_render = True
        set_layer_hidden(obj,True)
    return items,archived,clip_report,retained


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    before = blocked_probes()
    assert sum(t[0] for t in before)==len(before)
    items,archived,report,retained = assemble()
    fit = verify_fit()
    source_materials = {m for obj in items for m in obj.data.materials if m}
    bpy.data.libraries.write(str(COMPONENT),set(items),fake_user=True,compress=True)
    frame = StairFrame()
    views = [view(frame), view(frame,True)]
    write(OUT/'audit.json', {
        'version':320,'building':'CBG','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in items], 'changedObjects':[], 'archivedObjects':[obj.name for obj in archived],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in items},
        'protectedFingerprints':retained,'clippedSourceFaces':report,
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in items},
        'newMaterialGraphs':{m.name:material_fingerprint(m) for m in source_materials if m.name.startswith(PREFIX)},
        'reusedMaterialGraphs':{m.name:material_fingerprint(m) for m in source_materials if not m.name.startswith(PREFIX)},
        'sourceHashes':{str(p.relative_to(ROOT)):sha(p) for p in EVIDENCE},
        'sources':[{'title':'AccessAble 2025 pedestrian route and photos','url':ROUTE},
                   {'title':'RSHP Centre Building plan and project notes','url':'https://rshp.com/projects/education/lse-centre-building/'}],
        'fit':fit,'exteriorGeometryModes':['native campus','browser campus','browser building exterior'],
        'interiorGeometryMode':'Separate CBG public interior collection and room assets are retained.',
        'gallerySuggestions':[{'code':'CBG','name':'cbg-east-underpass','label':'Centre Building东侧架空通道',
                                'view':{key:views[0][key] for key in ('position','target','fov')}}],
        'views':views, 'scope':'Open the two surveyed ends of the ground-floor passage and connect its outside paving.',
        'limitations':['Portal widths reconcile the plan with the retained native columns. Trim positions and optical finish are approximations.',
                       'The current upper and lower streets use the same planar datum. A coordinated terrain survey and threshold model is needed before the 15-step component can be attached.'],
    })
    print('CBG_PASSAGE320_BUILT',fit,report,flush=True)


def render_view(camera_spec, output):
    scene, _ = campus()
    preview = bpy.data.scenes.new('CBG passage review')
    target = Vector(camera_spec['blenderTarget'])
    for obj in scene.objects:
        if obj.type=='MESH' and not obj.hide_render:
            points = [obj.matrix_world@Vector(p) for p in obj.bound_box]
            if all(min(p[i] for p in points)<target[i]+26 and max(p[i] for p in points)>target[i]-26 for i in (0,1)):
                preview.collection.objects.link(obj)
    camera = bpy.data.objects.new('Passage review camera',bpy.data.cameras.new('Passage review lens'))
    camera.location = camera_spec['blenderPosition']
    camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.sensor_fit = 'VERTICAL'
    camera.data.angle_y = math.radians(camera_spec['fov'])
    preview.collection.objects.link(camera)
    preview.camera = camera
    preview.render.engine = 'BLENDER_WORKBENCH'
    preview.display.shading.light = 'STUDIO'
    preview.display.shading.color_type = 'MATERIAL'
    preview.display.shading.show_shadows = False
    preview.display.shading.show_cavity = True
    preview.render.resolution_x,preview.render.resolution_y,preview.render.resolution_percentage = 1040,744,100
    preview.render.filepath = str(output)
    bpy.context.window.scene = preview
    bpy.ops.render.render(write_still=True,scene=preview.name)
    bpy.context.window.scene = scene
    bpy.data.scenes.remove(preview)
    bpy.data.objects.remove(camera,do_unlink=True)
    return str(output.relative_to(ROOT)),sha(output)


def review():
    audit = read(OUT/'audit.json')
    assert sha(BASE)==audit['baselineSha256']==BASE_SHA and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    assert all(h[0] for h in blocked_probes())
    views = dict((render_view(audit['views'][0],OUT/'before-east-passage.png'),))
    old_materials = {material.name:material for material in bpy.data.materials}
    with bpy.data.libraries.load(str(COMPONENT)) as (available, selected):
        assert set(available.objects)==set(audit['addedObjects'])
        selected.objects = audit['addedObjects']
    collection = bpy.data.collections[COLLECTION]
    for obj in selected.objects:
        for i,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            if name in old_materials:
                obj.data.materials[i] = old_materials[name]
        collection.objects.link(obj)
    for name in audit['archivedObjects']:
        source = bpy.data.objects[name]
        source.hide_render = True
        set_layer_hidden(source,True)
    assert all(object_fingerprint(bpy.data.objects[name])==value for name,value in audit['protectedFingerprints'].items())
    assert {obj.name:object_fingerprint(obj) for obj in selected.objects}==audit['addedFingerprints']
    assert verify_fit()==audit['fit']
    thresholds = adjacent_thresholds()
    views.update((render_view(audit['views'][0],OUT/'after-east-passage.png'),
                  render_view(audit['views'][1],OUT/'courtyard-passage-outlook.png')))
    assert len(set(views.values()))==3
    write(OUT/'fresh-process-verification.json', {'status':'passed-cbg-east-passage-reopen','freshBlenderProcess':True,
          'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views,
          'adjacentThresholds':thresholds})
    print('CBG_PASSAGE320_REOPENED',audit['fit'],flush=True)


if __name__=='__main__':
    build()

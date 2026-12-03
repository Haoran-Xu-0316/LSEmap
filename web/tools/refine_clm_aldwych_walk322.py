"""Rebuild the Clement House–Strand pedestrian approach against the retained road and threshold."""

import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_lincoln_fields_approaches310 import MeshBatch, activate, simple_material
from refine_portsmouth_exterior207 import material_fingerprint


BASE = ROOT / 'result/blender/v321-verified/LSE_campus_detailed_v321.blend'
BASE_SHA = '50966c915c60d49e929ea199974cf3d7c7966d7c01148285f5c9ad4ec8d5b793'
OUT = ROOT / 'result/blender/clm-aldwych-walk322'
COMPONENT = OUT / 'component.blend'
PLAN = OUT / 'plan.json'
REGISTRATION = OUT / 'registration.json'
SOURCES = ROOT / 'data/collections/clm-aldwych-walk322/sources.json'
COLLECTION = '03_PUBLIC_REALM'
GROUND = 'SITE216_Expanded_flat_map_datum'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
ISLAND = 'SITE211_Strand_forecourt_stone_courses'
ISLAND_JOINTS = 'SITE211_Strand_forecourt_joint_bed'
SILL = 'CLM296_west_sloped_stone_sill'
SLABS = 'SITE322_Clement_Aldwych_grey_flagstones'
BORDERS = 'SITE322_Clement_Aldwych_granite_verge_and_aggregate'
WAYFINDER = 'SITE322_Clement_Aldwych_wayfinding_totem'
OBJECTS = (SLABS, BORDERS, WAYFINDER)
REGISTERED = (
    ROAD, 'CLM_D3_GIS_footprint_base', SILL,
    'CLM196_FINISH_CLM_D3_paired_column_moulded_bases_caps',
    'CLM196_FINISH_CLM_D3_ground_plinth', 'CLM296_retained_other_door_thresholds',
    'SITE217_mapped_footway_edge', 'SITE316_footway_outside_Grange_Court',
    'SITE321_asphalt_footways_without_duplicate_Remnant_crossing', ISLAND,
    '03_PUBLIC_REALM_Plane_tree_trunk',
)
UP = Vector((0, 0, 1))
PALETTE = {
    'slab_0': (.309, .308, .291), 'slab_1': (.330, .330, .311),
    'slab_2': (.294, .304, .300), 'slab_3': (.310, .318, .316),
    'joint': (.259, .261, .251), 'aggregate': (.269, .238, .201),
    'kerb': (.361, .360, .341), 'cover': (.174, .179, .178),
    'navy': (.030, .046, .063), 'yellow': (.679, .458, .047),
    'plinth': (.124, .127, .129), 'map': (.092, .129, .158),
    'map_detail': (.251, .298, .298),
}
DOOR_ORIGIN = Vector((101.5576, -148.9347, 0))
DOOR_PARALLEL = Vector((.8998045, -.4362931, 0))
DOOR_OUTWARD = Vector((DOOR_PARALLEL.y, -DOOR_PARALLEL.x, 0))


def open_baseline():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return activate()


def register_surfaces():
    """Extract the local source polygons used by the footprint planner."""
    open_baseline()
    features = {}
    for name in REGISTERED:
        obj = bpy.data.objects[name]
        points = [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]
        polys = []
        for face in obj.data.polygons:
            ring = [points[index] for index in face.vertices]
            if not (max(p.x for p in ring) >= 89 and min(p.x for p in ring) <= 169
                    and max(p.y for p in ring) >= -180 and min(p.y for p in ring) <= -144):
                continue
            roof = .9 if name.endswith('_tree_trunk') else .13
            if min(p.z for p in ring) <= roof:
                polys.append([list(p) for p in ring])
        features[name] = polys
    OUT.mkdir(parents=True,exist_ok=True)
    REGISTRATION.write_text(json.dumps(features))


def material_name(key):
    return 'SITE322_Clement_' + key


def material_graphs():
    for key,color in PALETTE.items():
        simple_material(material_name(key),color,.88 if key in {
            'joint','kerb','aggregate','slab_0','slab_1','slab_2','slab_3'
        } else .68)


def add_surfaces(batch, faces):
    for key, coords in faces:
        batch.append([Vector(co) for co in coords], [tuple(range(len(coords)))], material_name(key))


def add_wayfinder(batch):
    # The names in the photographed directory are too small to resolve. Model the plate and color blocks only.
    origin = Vector((138.72, -156.93, .089))
    tangent = Vector((.968, .251, 0))
    face = Vector((-tangent.y,tangent.x,0))

    def solid(half,start,end,bottom,top,key):
        ring = [origin+tangent*u+face*v for u,v in ((-half,start),(half,start),(half,end),(-half,end))]
        batch.prism(ring,origin.z+bottom,origin.z+top,material_name(key))

    solid(.223,-.078,.078,0,.36,'plinth')
    solid(.199,-.060,.060,.21,2.27,'navy')
    solid(.192,-.063,.063,2.16,2.27,'yellow')
    for side in (-1,1):
        lo,hi=sorted((side*.061,side*.064))
        solid(.148,lo,hi,.77,1.48,'map')
        solid(.131,lo*1.002,hi*1.024,1.63,1.654,'map_detail')
        solid(.116,lo*1.003,hi*1.024,1.74,1.77,'map_detail')


def ray(scene, graph, xy):
    hit, location, normal, _, obj, _ = scene.ray_cast(
        graph, Vector((*xy,.38)), -UP, distance=.70)
    assert hit and normal.z>.88, (tuple(xy), obj.name if hit else None)
    return obj.name, location.z


def measure(plan, installed):
    scene = activate()
    graph = bpy.context.evaluated_depsgraph_get()
    tests = plan['surfaceSamples'] + plan['routeSamples']
    uncovered = 0
    obstructed = 0
    for xy in tests:
        name,z=ray(scene,graph,xy)
        uncovered += name == GROUND
        if installed:
            assert name in OBJECTS[:2] and -.053 < z < .093, (xy,name,z)
    for xy in plan['routeSamples']:
        hit,*_ = scene.ray_cast(graph, Vector((*xy,.16)), UP, distance=1.94)
        obstructed += hit
    if not installed:
        return {
            'surfaceProbes':len(tests), 'bareGroundProbes':uncovered,
            'obstructedCentreRouteProbes':obstructed
        }
    assert obstructed == 0
    crossing_step = 0.
    for sample in plan['crossingSamples']:
        name,z=ray(scene,graph,sample['paving'])
        assert name==BORDERS, (name,sample['paving'])
        crossing_step=max(crossing_step,abs(z-.024))
        for xy in sample['asphalt']:
            name,grade=ray(scene,graph,xy)
            assert name==ROAD and abs(grade-.024)<.00006, (xy,name,grade)
        name,grade=ray(scene,graph,sample['island'])
        assert name in (ISLAND,ISLAND_JOINTS) and abs(grade-.024)<.0041, (sample,name,grade)
    assert crossing_step<.012,(crossing_step,)
    sill_steps=[]
    for offset in (-.73,-.34,0.,.34,.73):
        edge=DOOR_ORIGIN+1.50*DOOR_OUTWARD+offset*DOOR_PARALLEL
        before=edge-.014*DOOR_OUTWARD
        after=edge+.024*DOOR_OUTWARD
        name,sill=ray(scene,graph,before.xy)
        assert name==SILL,(tuple(before),name,sill)
        name,walk=ray(scene,graph,after.xy)
        assert name in OBJECTS[:2],(tuple(after),name,walk)
        sill_steps.append(abs(walk-sill))
    assert max(sill_steps)<.012, sill_steps
    triangles = 0
    for name in OBJECTS:
        mesh=bpy.data.objects[name].data
        mesh.calc_loop_triangles()
        triangles += len(mesh.loop_triangles)
    assert triangles < 5200, triangles
    return {
        'surfaceProbes':len(tests), 'bareGroundProbes':uncovered,
        'clearCentreRouteProbes':len(plan['routeSamples']), 'clearAsphaltProbes':15,
        'retainedIslandProbes':5, 'thresholdJoins':len(sill_steps),
        'maximumThresholdJoinStepM':round(max(sill_steps),5),
        'maximumCrossingLipM':round(crossing_step,5),
        'centreRouteLengthM':plan['centreRouteLengthM'],
        'gradedPavingAreaM2':plan['planarPavingAreaM2'], 'netTriangles':triangles,
    }


def verify_fit():
    return measure(read(PLAN),True)


def source_hashes():
    manifest=read(SOURCES)
    hashes={row['path']:row['sha256'] for row in manifest['references'] if 'path' in row}
    assert all(sha(ROOT/path)==digest for path,digest in hashes.items())
    hashes.update({str(path.relative_to(ROOT)):sha(path) for path in (SOURCES,PLAN,REGISTRATION)})
    return manifest,hashes


def camera_pose():
    return Vector((131.4,-179.9,16.4)), Vector((122.3,-155.75,1.25))


def build():
    manifest,hashes=source_hashes()
    open_baseline()
    plan=read(PLAN)
    before=measure(plan,False)
    assert before['bareGroundProbes']>=350,before
    retained={name:object_fingerprint(bpy.data.objects[name]) for name in (SILL,ROAD,ISLAND,ISLAND_JOINTS)}
    material_graphs()
    slabs,borders,wayfinder = (MeshBatch(name) for name in OBJECTS)
    add_surfaces(slabs,plan['surfaces'])
    add_surfaces(borders,plan['borders'])
    add_wayfinder(wayfinder)
    objects=[batch.finish() for batch in (slabs,borders,wayfinder)]
    for obj in objects:
        del obj['sourceCrossings']
        obj['streetReference']='Clement House, Aldwych, Strand and Gladstone Memorial island'
        obj['dimensionStatus']=('Photo-estimated flagstones and crossing profile attached to the '
                                'retained OSM-registered road, building and island')
    fit=verify_fit()
    for name,digest in retained.items():
        assert object_fingerprint(bpy.data.objects[name])==digest
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    eye,target=camera_pose()
    view={'position':[eye.x,eye.z,-eye.y], 'target':[target.x,target.z,-target.y], 'fov':43}
    write(OUT/'audit.json',{
        'version':322, 'building':'SITE', 'destinationCollection':COLLECTION,
        'baselineSha256':BASE_SHA, 'componentPath':str(COMPONENT.relative_to(ROOT)),
        'componentSha256':sha(COMPONENT),'preExistingApproachFit':before,'fit':fit,
        'scope':manifest['scope'],'limitations':manifest['limitations'],
        'sources':manifest['references'],'sourceHashes':hashes,
        'addedObjects':list(OBJECTS),'archivedObjects':[],'changedObjects':[],
        'protectedObjectFingerprints':retained,
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
        'newMaterialGraphs':{material_name(key):material_fingerprint(bpy.data.materials[material_name(key)])
                             for key in PALETTE},
        'replacementMaterialBindings':{obj.name:[m.name for m in obj.data.materials] for obj in objects},
        'gallerySuggestions':[{'code':'CAMPUS','name':'clement-aldwych-footway',
                               'label':'Clement House临Aldwych步道','view':view}]
    })
    print('CLEMENT_WALK322_BUILT',before,fit,flush=True)


def render_views(objects):
    campus=activate()
    scene=bpy.data.scenes.new('Clement House Aldwych review')
    eye,target=camera_pose()
    for obj in campus.objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        bounds=[obj.matrix_world@Vector(co) for co in obj.bound_box]
        if all(min(p[i] for p in bounds)<target[i]+46 and max(p[i] for p in bounds)>target[i]-46
               for i in (0,1)):
            scene.collection.objects.link(obj)
    camera=bpy.data.objects.new('Clement review camera',bpy.data.cameras.new('Clement review camera'))
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera.location=eye
    camera.rotation_euler=(target-eye).to_track_quat('-Z','Y').to_euler()
    camera.data.sensor_fit='VERTICAL'
    camera.data.angle_y=math.radians(43)
    world=bpy.data.worlds.new('Clement review daylight')
    scene.world=world
    world.use_nodes=True
    background=world.node_tree.nodes['Background']
    background.inputs['Color'].default_value=(.72,.77,.85,1)
    background.inputs['Strength'].default_value=.60
    lamp=bpy.data.lights.new('Clement review sun','SUN')
    lamp.energy,lamp.angle=1.92,.19
    sun=bpy.data.objects.new(lamp.name,lamp)
    sun.rotation_euler=Vector((.24,.48,-1)).to_track_quat('-Z','Y').to_euler()
    scene.collection.objects.link(sun)
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=10,True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1176,784,100
    views={}
    poses={
        'walk':(eye,target),
        'crossing':(Vector((146.2,-170.1,2.65)),Vector((140.65,-156.92,.50))),
    }
    for location,(eye,focus) in poses.items():
        camera.location=eye
        camera.rotation_euler=(focus-eye).to_track_quat('-Z','Y').to_euler()
        for phase in ('before','after'):
            for obj in objects:
                obj.hide_render=phase=='before'
            preview=OUT / f'{phase}-clement-aldwych-{location}.png'
            scene.render.filepath=str(preview)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            views[str(preview.relative_to(ROOT))]=sha(preview)
    assert len(set(views.values()))==4
    return views


def review():
    audit=read(OUT/'audit.json')
    assert sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==checksum for path,checksum in audit['sourceHashes'].items())
    open_baseline()
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert sorted(available.objects)==sorted(OBJECTS)
        loaded.objects=list(OBJECTS)
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    for name,digest in audit['protectedObjectFingerprints'].items():
        assert object_fingerprint(bpy.data.objects[name])==digest
    for name,digest in audit['newMaterialGraphs'].items():
        assert material_fingerprint(bpy.data.materials[name])==digest
    assert verify_fit()==audit['fit']
    views=render_views(loaded.objects)
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-clement-aldwych-walk-reopen', 'freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':audit['componentSha256'],
        'fit':audit['fit'],'views':views,
    })
    print('CLEMENT_WALK322_REOPENED',flush=True)


if __name__=='__main__':
    mode=sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'review' if COMPONENT.exists() else 'build'
    {'register':register_surfaces,'build':build,'review':review}[mode]()

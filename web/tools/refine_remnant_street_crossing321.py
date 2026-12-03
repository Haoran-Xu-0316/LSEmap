"""Connect the two photographed Remnant Street pedestrian landings."""

from dataclasses import dataclass
from pathlib import Path
import math
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'web/tools'))
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint, set_layer_hidden
from refine_lincoln_fields_approaches310 import MeshBatch, RoadSurface, activate, simple_material
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT / 'result/blender/v320-verified/LSE_campus_detailed_v320.blend'
BASE_SHA = 'bdd18da035854fd630aff0f08b1e963f93b2bf86fa3163ebc1223f6eb425c824'
OUT = ROOT / 'result/blender/remnant-street-crossing321'
COMPONENT = OUT / 'component.blend'
SOURCES = ROOT / 'data/collections/remnant-street321/sources.json'
COLLECTION = '03_PUBLIC_REALM'
CROSSING = 'way/1332091729'
APPROACHES = ('way/1332091728', 'way/1332091730')
GROUND = 'SITE216_Expanded_flat_map_datum'
ROAD = 'STREET227_Asphalt_clipped_beneath_retained_stone'
ACCEPTED_FOOTWAYS = {'SITE217_mapped_footway_edge', 'SITE294_footways_outside_northwest_forecourt',
                     'SITE316_footway_outside_Grange_Court'}
APRON = 'SITE321_Remnant_Street_graded_stone_landings'
TACTILE = 'SITE321_Remnant_Street_muted_tactile_slabs'
STUDS = 'SITE321_Remnant_Street_crossing_studs'
FURNITURE = 'SITE321_Remnant_Street_signal_posts_and_controls'
LEGACY_FOOTWAY = 'SITE294_footways_outside_northwest_forecourt'
RETAINED_FOOTWAYS = 'SITE321_asphalt_footways_without_duplicate_Remnant_crossing'
DETAILS = (APRON, TACTILE, STUDS, FURNITURE)
OBJECTS = (*DETAILS, RETAINED_FOOTWAYS)
WHITE = 'COURTS212_white_tennis_paint'
IRON = 'SITE_V47_iron'
STONE = tuple(f'SITE321_Remnant_paving_{i}' for i in range(3))
KERB = 'SITE321_Remnant_granite_kerb'
RED = 'SITE321_Remnant_muted_tactile'
COVER = 'SITE321_Remnant_utility_cover'
YELLOW = 'SITE321_Remnant_crossing_button'
LENS = 'SITE321_Remnant_unlit_signal_lens'
GRADE = .024
UP = Vector((0, 0, 1))
WIDTHS = (-1.76, -1.34, -.90, -.46, -.02, .42, .86, 1.30, 1.74)
DEPTHS = (0., .21, .63, 1.05, 1.47, 2.05, 2.68, 3.23)
PROBE_WIDTHS = (-.97, -.7, -.35, 0., .35, .7, .97)


def registration():
    site = read(ROOT / 'result/blender/site_geometry.json')
    paths = {r['id']: [Vector((*xy, 0)) for xy in r['geometry']['coordinates']]
             for r in site['roads'] if r['id'] in (CROSSING, *APPROACHES)}
    source = next(r for r in read(ROOT / 'data/collections/streets/derived/roads.geojson')['features']
                  if r['id'] == CROSSING)
    tags = source['properties']
    assert tags['crossing:markings'] == 'dots' and tags['crossing:signals'] == 'yes'
    north, signal_node, south = paths[CROSSING]
    assert north == paths[APPROACHES[0]][-1] and south == paths[APPROACHES[1]][0]
    axis = (north - south).normalized()
    across = axis.cross(UP)
    assert abs((signal_node - south).dot(across)) < .018
    return north, south, axis, across


def interpolate(stations, query):
    for (x0, value0), (x1, value1) in zip(stations, stations[1:]):
        if x0 <= query <= x1:
            fraction = (query - x0) / (x1 - x0)
            return value0 * (1 - fraction) + value1 * fraction
    raise ValueError(query)


@dataclass
class Landing:
    origin: Vector
    outward: Vector
    across: Vector
    road_edges: list[float]
    north_bank: bool

    def width_scale(self, depth):
        return interpolate(((0., 1.), (1.47, 1.), (3.23, .65)), depth)

    def point(self, width, depth):
        edge = interpolate(list(zip(WIDTHS, self.road_edges)), width)
        skew = interpolate(((0., 0.), (.85, 0.), (3.23, -.86 if self.north_bank else -1.50)), depth)
        rise = interpolate(((0., 0.), (.21, .009), (1.05, .049), (1.47, .062), (3.23, 0.)), depth)
        shoulder = max(0., (abs(width) - .95) / .81) * .050 * (1 - depth / 3.23)
        return (self.origin + self.outward * (edge + depth)
                + self.across * (width * self.width_scale(depth) + skew) + UP * (GRADE + .0029 + rise + shoulder))


def registered_landings(road):
    north, south, axis, across = registration()
    banks = []
    for origin, outward, north_bank in ((north, axis, True), (south, -axis, False)):
        edges = []
        for width in WIDTHS:
            start = origin + across * width
            stations = [i * .025 for i in range(-14, 38)]
            supported = [s for s in stations if road.supports(start + outward * s)]
            assert supported and supported[-1] < stations[-1], (north_bank, width, supported[-1:])
            low, high = supported[-1], supported[-1] + .025
            for _ in range(12):
                midpoint = (low + high) / 2
                if road.supports(start + outward * midpoint):
                    low = midpoint
                else:
                    high = midpoint
            # Meet the road with a narrow setback to keep the authored surfaces layered cleanly.
            edges.append((low + high) / 2 + .002)
        banks.append(Landing(origin, outward, across, edges, north_bank))
    return banks


def terrain_face(batch, ring, material, thickness=0):
    """Emit one sloped stone face, optionally with a visible sealed leading edge."""
    if (ring[1] - ring[0]).cross(ring[-1] - ring[0]).z < 0:
        ring.reverse()
    if not thickness:
        batch.append(ring, [(0, 1, 2, 3)], material)
        return
    base = [point.copy() for point in ring]
    for v in base:
        v.z = GRADE - .018
    sides = [(i, (i+1)%4, (i+1)%4+4, i+4) for i in range(4)]
    batch.append(base + ring, [(3, 2, 1, 0), (4, 5, 6, 7), *sides], material)


def rectangle(bank, left, right, start, end, padding=0):
    return [bank.point(u, d) for u, d in ((left+padding, start+padding), (right-padding, start+padding),
                                          (right-padding, end-padding), (left+padding, end-padding))]


def make_landings(banks, stone, tactile, fixture):
    for index, bank in enumerate(banks):
        for col, (left, right) in enumerate(zip(WIDTHS, WIDTHS[1:])):
            for row, (start, end) in enumerate(zip(DEPTHS, DEPTHS[1:])):
                is_tactile = 1 <= col <= 6 and (row in (1, 2) or row == 3 and col in (2, 3, 4))
                is_cover = (col, row) == ((4, 2) if bank.north_bank else (3, 2))
                slab = STONE[(index + 2*col + row) % len(STONE)]
                material = COVER if is_cover else RED if is_tactile else slab
                terrain_face(stone, rectangle(bank, left, right, start, end), KERB if row == 0 else slab,
                             thickness=row in (0, 6) or col in (0, 7))
                if row == 0:
                    continue
                ring = [v + UP * .005 for v in rectangle(bank, left, right, start, end, .008)]
                terrain_face(tactile if is_tactile else stone, ring, material)
                if is_cover:
                    for j in range(4):
                        a = left + .05 + j * .086
                        rib = [point + UP * .007 for point in rectangle(bank,a,a+.020,start+.034,end-.034)]
                        terrain_face(tactile, rib, IRON)
                elif is_tactile:
                    for i in (1, 2):
                        for j in (1, 2):
                            point=bank.point(left+(right-left)*i/3,start+(end-start)*j/3) + UP*.005
                            tactile.profile(point, ((-.0008,.017),(.004,.013)), 6, RED, cap=False)

        post = bank.point(1.53, .56)
        fixture.profile(post, ((-.01, .069), (.06, .069), (.14, .049),(2.58,.049)), 8, IRON)
        for start,end,half,front,back,material in ((.94,1.11,.063,-.089,-.044,YELLOW),
                                                    (2.12,2.57,.102,-.129,-.044,IRON),
                                                    (2.20,2.35,.070,-.134,-.126,LENS),
                                                    (2.37,2.51,.070,-.134,-.126,LENS)):
            ring = [post + bank.across*w + bank.outward*d for w,d in
                    ((-half,front),(half,front),(half,back),(-half,back))]
            fixture.prism(ring,post.z+start,post.z+end,material)


def stud_centres():
    north,south,axis,across=registration()
    return [(south + axis*(.41 + ((north-south).length-.82)*i/8) + across*side)
            for side in (-1.23,1.23) for i in range(9)]


def make_studs(batch, road):
    _,_,axis,across=registration()
    for index, centre in enumerate(stud_centres()):
        assert road.supports(centre), centre
        size=.052 if index%3 else .056
        ring=[centre+axis*x+across*y+UP*(GRADE+.0033)
              for x,y in ((-size,-size),(size,-size),(size,size),(-size,size))]
        terrain_face(batch, ring, WHITE)


def duplicate_footway_polygons(obj):
    north,south,axis,across=registration()
    length=(north-south).length
    vertices=[obj.matrix_world@v.co-south for v in obj.data.vertices]
    return [p.index for p in obj.data.polygons if all(
        -.041 < vertices[i].dot(axis) < length+.041 and abs(vertices[i].dot(across)) < .823
        for i in p.vertices)]


def discard_duplicate_crossing(road):
    source=bpy.data.objects[LEGACY_FOOTWAY]
    removed=duplicate_footway_polygons(source)
    assert len(removed)==11
    for index in removed:
        face=source.data.polygons[index]
        for vertex in face.vertices:
            p=source.matrix_world@source.data.vertices[vertex].co
            assert road.supports(p-UP*p.z), (index,tuple(p))
    copy=source.copy()
    copy.name=RETAINED_FOOTWAYS
    copy.data=source.data.copy()
    mesh=bmesh.new()
    mesh.from_mesh(copy.data)
    mesh.faces.ensure_lookup_table()
    bmesh.ops.delete(mesh,geom=[mesh.faces[i] for i in removed],context='FACES_ONLY')
    mesh.to_mesh(copy.data)
    mesh.free()
    copy.data.update()
    copy['webGeometrySource']=LEGACY_FOOTWAY
    copy['destinationCollection']=COLLECTION
    bpy.data.collections[COLLECTION].objects.link(copy)
    source.hide_render=True
    set_layer_hidden(source,True)
    return copy


def make_materials():
    colors = {STONE[0]:((.236,.229,.213),.87), STONE[1]:((.268,.258,.242),.86),
              STONE[2]:((.205,.204,.193),.89), KERB:((.302,.288,.264),.87),
              RED:((.288,.136,.138),.83), COVER:((.069,.065,.060),.78),
              YELLOW:((.510,.389,.039),.66), LENS:((.047,.073,.068),.37)}
    for name, (color, roughness) in colors.items():
        simple_material(name,color,roughness)
    return tuple(colors)


def ray(scene, graph, p):
    hit, location, normal, _, obj, _ = scene.ray_cast(graph,Vector((*p.xy,.45)),-UP,distance=.71)
    assert hit and normal.z > (.55 if obj.name == TACTILE else .91), (tuple(p),obj.name if hit else None)
    return obj.name, location.z


def measure(banks, installed):
    scene=activate()
    graph=bpy.context.evaluated_depsgraph_get()
    missing=0
    probes=0
    for bank in banks:
        for i in range(1,26):
            depth=.032 + (3.19-.032)*i/26
            for width in PROBE_WIDTHS:
                p=bank.point(width/bank.width_scale(depth),depth)
                name,z=ray(scene,graph,p)
                missing += name == GROUND
                probes += 1
                if installed:
                    assert name in (APRON,TACTILE) and abs(z-p.z)<.012, (tuple(p),name,z)
                    hit,*_=scene.ray_cast(graph,p+UP*.31,UP,distance=2.)
                    assert not hit, tuple(p)
    if not installed:
        return {'uncoveredApproachProbes':missing, 'approachProbes':probes}
    for p in stud_centres():
        name,z=ray(scene,graph,p)
        assert name==STUDS and abs(z-(GRADE+.0033))<.00007,(tuple(p),name,z)
    for bank in banks:
        for width in (-.88,-.44,0.,.44,.88):
            approach=bank.point(width,.004)
            name,z=ray(scene,graph,approach)
            assert name==APRON and abs(z-GRADE)<.012,(name,z,tuple(approach))
            name,z=ray(scene,graph,approach-bank.outward*.024)
            assert name==ROAD or name in ACCEPTED_FOOTWAYS,(name,z,tuple(approach))
    north,south,*_=registration()
    for i in range(32):
        p=south.lerp(north,.035+.93*i/31)
        name,z=ray(scene,graph,p)
        assert name==ROAD and abs(z-GRADE)<.00007,(tuple(p),name,z)
    old,retained=(bpy.data.objects[n] for n in (LEGACY_FOOTWAY,RETAINED_FOOTWAYS))
    assert old.hide_render and not retained.hide_render
    assert not duplicate_footway_polygons(retained)
    removed=len(old.data.polygons)-len(retained.data.polygons)
    assert removed==11
    triangles=-removed
    for name in DETAILS:
        mesh=bpy.data.objects[name].data
        mesh.calc_loop_triangles()
        triangles+=len(mesh.loop_triangles)
    return {'approachProbes':probes, 'uncoveredApproachProbes':missing,'kerbJoinProbes':20,
            'clearApproachWidthM':1.90,'mappedCrossingLengthM':round((north-south).length,3),
            'maximumApproachRiseM':.062, 'whiteStuds':len(stud_centres()),'netTriangles':triangles,
            'duplicateFootwayTrianglesRemoved':removed,'uninterruptedRoadProbes':32}


def verify_fit():
    return measure(registered_landings(RoadSurface()), True)


def set_camera():
    north,south,axis,across=registration()
    target=(north+south)/2 + UP*.16
    position=target - axis*6.0 + across*4.4 + UP*5.65
    return position, target


def build():
    refs=read(SOURCES)
    hashes={r['path']:r['sha256'] for r in refs['references'] if 'path' in r}
    assert all(sha(ROOT/p)==s for p,s in hashes.items())
    hashes[str(SOURCES.relative_to(ROOT))]=sha(SOURCES)
    assert sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    banks=registered_landings(road:=RoadSurface())
    before=measure(banks,False)
    assert before['uncoveredApproachProbes']>20
    materials=make_materials()
    stone,tactile,studs,fixture=(MeshBatch(name) for name in DETAILS)
    make_landings(banks,stone,tactile,fixture)
    make_studs(studs,road)
    objects=[batch.finish() for batch in (stone,tactile,studs,fixture)]
    for obj in objects:
        obj['sourceCrossings']=CROSSING
    objects.append(discard_duplicate_crossing(road))
    fit=verify_fit()
    assert fit['netTriangles']<3000
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    position,target=set_camera()
    view={'position':[position.x,position.z,-position.y],'target':[target.x,target.z,-target.y],'fov':44}
    write(OUT/'audit.json',{'version':321,'building':'SITE','destinationCollection':COLLECTION,
          'baselineSha256':BASE_SHA,'componentPath':str(COMPONENT.relative_to(ROOT)),
          'componentSha256':sha(COMPONENT),'preExistingApproachFit':before,'fit':fit,'scope':refs['scope'],
          'limitations':refs['limitations'],'sources':refs['references'],'sourceHashes':hashes,
          'addedObjects':list(OBJECTS),'archivedObjects':[LEGACY_FOOTWAY],'changedObjects':[],
          'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},
          'newMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name]) for name in materials},
          'replacementMaterialBindings':{o.name:[m.name for m in o.data.materials] for o in objects},
          'reusedMaterialGraphs':{name:material_fingerprint(bpy.data.materials[name]) for name in
                                  (IRON,WHITE,*bpy.data.objects[LEGACY_FOOTWAY].data.materials.keys())},
          'gallerySuggestions':[{'code':'CAMPUS','name':'remnant-crossing','label':'Remnant Street落坡路缘与过街白点',
                                 'view':view}]})
    print('REMNANT321_BUILT',before,fit,flush=True)


def render_views(objects):
    campus=activate()
    scene=bpy.data.scenes.new('Remnant Street review')
    position,target=set_camera()
    source=bpy.data.objects[LEGACY_FOOTWAY]
    for obj in campus.objects:
        if obj.type!='MESH' or obj.hide_render and obj!=source:
            continue
        bounds=[obj.matrix_world@Vector(co) for co in obj.bound_box]
        if all(min(p[i] for p in bounds)<target[i]+37 and max(p[i] for p in bounds)>target[i]-37 for i in (0,1)):
            scene.collection.objects.link(obj)
    camera=bpy.data.objects.new('Remnant review camera',bpy.data.cameras.new('Remnant review camera'))
    scene.collection.objects.link(camera)
    scene.camera=camera
    camera.location=position
    camera.rotation_euler=(target-position).to_track_quat('-Z','Y').to_euler()
    camera.data.sensor_fit='VERTICAL'
    camera.data.angle_y=math.radians(44)
    scene.world=bpy.data.worlds.new('Remnant review daylight')
    scene.world.use_nodes=True
    background=scene.world.node_tree.nodes['Background']
    background.inputs['Color'].default_value=(.72,.77,.85,1)
    background.inputs['Strength'].default_value=.65
    lamp=bpy.data.lights.new('Remnant review sun','SUN')
    lamp.energy,lamp.angle=1.75,.20
    sun=bpy.data.objects.new(lamp.name,lamp)
    sun.rotation_euler=Vector((.24,.48,-1)).to_track_quat('-Z','Y').to_euler()
    scene.collection.objects.link(sun)
    bpy.context.window.scene=scene
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=10,True
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1100,880,100
    views={}
    for state in ('before','after'):
        for obj in objects:
            obj.hide_render=state=='before'
        source.hide_render=state=='after'
        preview=OUT/f'{state}-remnant-crossing.png'
        scene.render.filepath=str(preview)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(preview.relative_to(ROOT))]=sha(preview)
    assert len(set(views.values()))==2
    return views


def review():
    audit=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/p)==h for p,h in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    materials=set(bpy.data.materials.keys())
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(OBJECTS)
        loaded.objects=list(OBJECTS)
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        for i,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i]=bpy.data.materials[name]
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    source=bpy.data.objects[LEGACY_FOOTWAY]
    source.hide_render=True
    set_layer_hidden(source,True)
    for name in set(bpy.data.materials.keys())-materials:
        mat=bpy.data.materials[name]
        if mat.users==0:
            bpy.data.materials.remove(mat)
    assert verify_fit()==audit['fit']
    views=render_views(loaded.objects)
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-remnant-crossing-reopen','freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views,
    })
    print('REMNANT321_REOPENED',flush=True)


if __name__=='__main__':
    review() if COMPONENT.exists() else build()

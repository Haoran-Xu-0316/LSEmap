"""Restore the photographed stone seating and planted edges west of St Clement Danes."""

import math
from pathlib import Path
from random import Random

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import object_fingerprint
from refine_lincoln_fields_approaches310 import MeshBatch, activate, simple_material
from refine_portsmouth_exterior207 import material_fingerprint

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'result/blender/v331-verified/LSE_campus_detailed_v331.blend'
BASE_SHA = 'dd69c1944c63d05e1b025f5926c44fda635dae38afc9004f9768cb22ea8a2bf5'
DATA = ROOT / 'data/collections/strand-public-realm332'
OUT = ROOT / 'result/blender/strand-public-realm332'
COMPONENT = OUT / 'component.blend'
COLLECTION = '03_PUBLIC_REALM'
PREFIX = 'SITE332_Strand_garden_'
NAMES = tuple(PREFIX + role for role in ('stone_seat_walls', 'iroko_seat_slats', 'copper_metalwork', 'raised_planting'))
PAVEMENT = ('SITE211_Strand_forecourt_stone_courses', 'SITE211_Strand_forecourt_joint_bed',
            'SITE217_mapped_footway_edge', 'SITE329_asphalt_footways_without_verified_crossing_duplicates')
PROTECTED = (*PAVEMENT, 'SITE216_Expanded_flat_map_datum', 'STREET227_Asphalt_clipped_beneath_retained_stone',
             'SITE322_Clement_Aldwych_grey_flagstones', 'CHURCH212_nave_walls', '03_PUBLIC_REALM_Plane_tree_trunk')
FLOOR, SOIL, SLAT_TOP = .018, .245, .478
DOWN = Vector((0, 0, -1))
PALETTE = {
    'limestone': ((.52,.495,.455), .84, 0),
    'limestone_light': ((.565,.54,.499), .83, 0),
    'limestone_deep': ((.47,.446,.414), .86, 0),
    'iroko': ((.372,.233,.127), .55, 0),
    'iroko_golden': ((.414,.263,.146), .53, 0),
    'iroko_muted': ((.326,.205,.116), .58, 0),
    'copper': ((.375,.124,.079), .45, .26),
    'seat_carrier': ((.084,.042,.034), .51, .40),
    'loam': ((.105,.127,.041), .93, 0),
    'leaf': ((.090,.150,.036), .85, 0),
    'leaf_light': ((.149,.214,.049), .85, 0),
    'grass': ((.188,.245,.071), .83, 0),
    'lavender': ((.169,.091,.223), .78, 0),
    'cream': ((.63,.58,.37), .78, 0),
    'amber': ((.62,.255,.041), .77, 0),
}
COLOR_STONE = ('limestone','limestone_light','limestone','limestone_deep')
COLOR_SLAT = ('iroko','iroko_golden','iroko','iroko_muted')


def plan():
    return read(DATA/'registration.json')


def source_hashes():
    inputs = {row['path']: row['sha256'] for row in read(DATA/'sources.json')['references'] if 'path' in row}
    assert all(sha(ROOT/name) == d for name, d in inputs.items())
    for path in (Path(__file__), DATA/'registration.json', DATA/'sources.json'):
        inputs[path.relative_to(ROOT).as_posix()] = sha(path)
    return inputs


def open_base():
    assert sha(BASE) == BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE))
    return activate()


def point_in_ring(point, ring):
    x,y = point
    inside = False
    for a,b in zip(ring, ring[1:]+ring[:1]):
        if (a[1] > y) != (b[1] > y) and x < a[0] + (y-a[1])*(b[0]-a[0])/(b[1]-a[1]):
            inside = not inside
    return inside


def corner_cut(ring, closed):
    """Round the traced turns without importing a high-resolution curve."""
    result = [] if closed else [ring[0]]
    pairs = zip(ring, ring[1:]+ring[:1]) if closed else zip(ring, ring[1:])
    for a,b in pairs:
        result.extend((a.lerp(b, .23), a.lerp(b, .77)))
    if not closed:
        result.append(ring[-1])
    return result


def stations(ring):
    distances = [0.]
    for a,b in zip(ring, ring[1:]):
        distances.append(distances[-1]+(b-a).length)
    return distances


def route_point(ring, distances, distance):
    for a,b,d0,d1 in zip(ring, ring[1:], distances, distances[1:]):
        if distance <= d1 + 1e-7:
            return a.lerp(b, min(1.,(distance-d0)/(d1-d0)))
    return ring[-1]


def oriented_route(ring, distances, distance):
    position = route_point(ring, distances, distance)
    ahead = route_point(ring, distances, min(distances[-1],distance+.028))
    behind = route_point(ring, distances, max(0,distance-.028))
    tangent = (ahead-behind).normalized()
    return position, tangent, Vector((tangent.y,-tangent.x))


def profile_sweep(batch, centres, profile, material, closed=False):
    """Extrude a closed section along the actual polyline, including end faces."""
    vertices=[]
    for i,p in enumerate(centres):
        last=len(centres)-1
        before = centres[(i-1)%(last+1)] if closed else centres[max(i-1,0)]
        after = centres[(i+1)%(last+1)] if closed else centres[min(i+1,last)]
        tangent = (after-before).normalized()
        side = Vector((tangent.y,-tangent.x))
        for width,z in profile:
            xy = p+side*width
            vertices.append(Vector((xy.x,xy.y,z)))
    n=len(profile)
    faces=[] if closed else [tuple(range(n)), tuple(reversed(range(len(vertices)-n,len(vertices))))]
    for i in range(len(centres) if closed else len(centres)-1):
        following=(i+1)%len(centres)*n
        for j in range(n):
            k=(j+1)%n
            faces.append((i*n+j,following+j,following+k,i*n+k))
    batch.append(vertices,faces,material)


def rectangle(centre,tangent,side,a,b,c,d):
    return [centre + tangent*u + side*v for u,v in ((a,c),(b,c),(b,d),(a,d))]


def bed_meshes(bed, index, stone, slats, metal, plants):
    ring = [Vector(p) for p in bed['ring']]
    positive = sum(a.x*b.y-a.y*b.x for a,b in zip(ring,ring[1:]+ring[:1]))
    assert positive < 0, bed['name']
    boundary = corner_cut(ring, True)
    interior = sum(boundary,Vector((0,0)))/len(boundary)
    soil = [interior+(p-interior)*.974 for p in boundary]
    plants.prism([p.to_3d() for p in soil],FLOOR,SOIL,PREFIX+'loam')
    # The narrow powder-coated retaining edge follows the entire planting outline.
    profile_sweep(metal,boundary,((-.024,FLOOR),(.004,FLOOR),(.004,.279),(-.024,.279)),PREFIX+'copper',closed=True)
    path = corner_cut([ring[i] for i in bed['seating']],False)
    distances = stations(path)
    length = distances[-1]
    blocks = math.ceil(length/1.24)
    for n in range(blocks):
        a,b=length*n/blocks+.002,length*(n+1)/blocks-.002
        centres=[route_point(path,distances,s) for s in [a,*[d for d in distances[1:-1] if a < d < b],b]]
        profile_sweep(stone,centres,((-.205,FLOOR),(.251,FLOOR),(.265,.059),(.265,.369),
                       (.229,.391),(-.205,.391)),PREFIX+COLOR_STONE[(n+index)%len(COLOR_STONE)])
    profile_sweep(metal,path,((-.235,.376),(.247,.376),(.247,.411),(-.235,.411)),PREFIX+'seat_carrier')
    slat_count = round(length/.049)
    pitch = length/slat_count
    for n in range(slat_count):
        centre,tangent,_ = oriented_route(path,distances,(n+.5)*pitch)
        centres=[centre-tangent*(pitch-.006)/2,centre+tangent*(pitch-.006)/2]
        profile_sweep(slats,centres,((-.255,.403),(.256,.403),(.277,.435),(.246,SLAT_TOP),
                       (-.240,SLAT_TOP),(-.257,.464)),PREFIX+COLOR_SLAT[(n*23+index+n//10)%len(COLOR_SLAT)])
    arm_count=max(2,round(length/1.33))
    for n in range(arm_count+1):
        pos,tangent,side=oriented_route(path,distances,.115+(length-.23)*n/arm_count)
        for a,b,c,d,z0,z1 in ((-.019,.019,-.20,.20,SLAT_TOP-.006,.499),
                               (-.018,.018,-.20,-.181,.497,.640),
                               (-.018,.018,.181,.20,.497,.640),
                               (-.018,.018,-.20,.20,.637,.66)):
            metal.prism([p.to_3d() for p in rectangle(pos,tangent,side,a,b,c,d)],z0,z1,PREFIX+'copper')
    foliage(plants, soil, bed['treeExclusions'], index)
    return path, round(length,4), slat_count, arm_count+1


def foliage(batch, ring, tree_sites, seed):
    """Opaque folded leaves and flower tips give distant texture without a texture atlas."""
    rng=Random(332+seed)
    lo=[min(v[i] for v in ring) for i in (0,1)]
    hi=[max(v[i] for v in ring) for i in (0,1)]
    centre=sum(ring,Vector((0,0)))/len(ring)
    inner_ring=[centre+(v-centre)*.92 for v in ring]
    # Low perennial cover closes the gaps between the separately shaped grasses.
    spacing=.56
    for i in range(math.ceil((hi[0]-lo[0])/spacing)):
        for j in range(math.ceil((hi[1]-lo[1])/spacing)):
            p=Vector((lo[0]+spacing*(i+rng.uniform(.26,.74)),lo[1]+spacing*(j+rng.uniform(.23,.77))))
            if not point_in_ring(p, inner_ring) or any((p-Vector(site)).length < .46 for site in tree_sites):
                continue
            radius=rng.uniform(.21,.37)
            angle=rng.uniform(0,math.tau)
            blades=[Vector((p.x+radius*math.cos(angle+k*math.tau/6),
                            p.y+radius*math.sin(angle+k*math.tau/6),SOIL+rng.uniform(.010,.032))) for k in range(6)]
            vertices=[Vector((p.x,p.y,SOIL+rng.uniform(.066,.13))),*blades]
            batch.append(vertices,[(0,k+1,(k+1)%6+1) for k in range(6)],
                         PREFIX+rng.choice(('leaf','leaf','leaf_light','grass')),smooth=True)

    for _ in range(130):
        p=Vector(tuple(rng.uniform(a,b) for a,b in zip(lo,hi)))
        if not point_in_ring(p, inner_ring) or any((p-Vector(site)).length < .60 for site in tree_sites):
            continue
        direction=rng.uniform(0,math.tau)
        h,r=rng.uniform(.125,.375),rng.uniform(.083,.19)
        for k in range(3):
            a=direction+math.tau*k/3+rng.uniform(-.26,.26)
            u=Vector((math.cos(a),math.sin(a)))
            v=Vector((-u.y,u.x))
            mid=p+r*.47*u
            end=p+r*u
            point=lambda q,z:Vector((q.x,q.y,z))
            vertices=(point(p,SOIL),point(mid+.029*v,SOIL+.56*h),point(end,SOIL+h),
                      point(mid-.029*v,SOIL+.56*h),point(mid,SOIL+.70*h))
            batch.append(vertices,((0,1,4),(1,2,4),(2,3,4),(3,0,4)),
                         PREFIX+rng.choice(('leaf','leaf','leaf_light','grass')))
        if rng.random() < .23:
            flower_height=SOIL+h+rng.uniform(.07,.15)
            batch.profile(Vector((p.x,p.y,SOIL)),((0,.009),(flower_height-SOIL,.007)),3,PREFIX+'leaf',smooth=False)
            batch.profile(Vector((p.x,p.y,flower_height)),((-.018,.022),(.013,.032),(.037,.006)),
                          4,PREFIX+rng.choice(('lavender','lavender','cream','amber')),smooth=False)


def mesh_tree(obj):
    vertices=[obj.matrix_world@v.co for v in obj.data.vertices]
    return BVHTree.FromPolygons(vertices,[tuple(f.vertices) for f in obj.data.polygons])


def pavement_height(trees, p):
    hits = [t.ray_cast(Vector((p.x,p.y,.20)),DOWN,.28)[0] for t in trees]
    return max((point.z for point in hits if point is not None), default=-1.)


def bench_probe_points(path):
    distances=stations(path)
    count=math.ceil(distances[-1]/.15)
    for i in range(count):
        point,_,side=oriented_route(path,distances,(i+.5)*distances[-1]/count)
        yield from (point+side*offset for offset in (-.195,0,.246))


def verify_fit():
    scene=activate()
    deps=bpy.context.evaluated_depsgraph_get()
    doc=plan()
    ground=tuple(mesh_tree(scene.objects[n]) for n in PAVEMENT if n in scene.objects)
    slab_hits=[]
    seat_caps=[]
    planter_edges=[]
    hall_paths=[Vector(p) for p in doc['route']]
    for bed in doc['beds']:
        ring = [Vector(p) for p in bed['ring']]
        boundary=corner_cut(ring,True)
        for a,b in zip(boundary,boundary[1:]+boundary[:1]):
            for fraction in (0.,.25,.5,.75):
                p=a.lerp(b,fraction)
                z=pavement_height(ground,p)
                assert .020 <= z <= .025,(bed['name'],'planter edge',tuple(p),z)
                planter_edges.append(z)
        path=corner_cut([ring[i] for i in bed['seating']],False)
        for p in bench_probe_points(path):
            z = pavement_height(ground,p)
            assert .020 <= z <= .025,(bed['name'], tuple(p), z)
            slab_hits.append(z)
        top=mesh_tree(scene.objects[NAMES[1]])
        arc=stations(path)
        count=round(arc[-1]/.049)
        for i in range(count):
            p=route_point(path,arc,(i+.5)*arc[-1]/count)
            hit=top.ray_cast(Vector((p.x,p.y,.61)),DOWN,.24)[0]
            assert hit is not None and abs(hit.z-SLAT_TOP) < .001,(bed['name'],i)
            seat_caps.append(hit.z)
    passage=[]
    for a,b in zip(hall_paths,hall_paths[1:]):
        u=(b-a).normalized()
        across=Vector((u.y,-u.x))*doc['routeClearWidthMetres']/2
        for i in range(math.ceil((b-a).length/.17)+1):
            p=a.lerp(b,min(1.,i*.17/(b-a).length))
            for fraction in (-1.,-.5,0.,.5,1.):
                q=p+across*fraction
                found, hit, normal, _, obj, _=scene.ray_cast(deps,Vector((q.x,q.y,1.95)),DOWN,distance=2.15)
                assert found and obj.name in PAVEMENT and .020 <= hit.z <= .025 and normal.z>.99,(tuple(q), obj.name if found else None)
                passage.append(hit.z)
    objects=[scene.objects[name] for name in NAMES]
    triangles=sum(sum(len(f.vertices)-2 for f in obj.data.polygons) for obj in objects)
    assert triangles < 17000, triangles
    assert all(material and not any(n.type=='TEX_IMAGE' for n in material.node_tree.nodes)
               for obj in objects for material in obj.data.materials)
    return {'retainedPavingWallSupportProbes':len(slab_hits),'slatTopProbes':len(seat_caps),
            'planterEdgeSupportProbes':len(planter_edges),
            'clearPedestrianRouteProbes':len(passage),'testedPathWidthMetres':doc['routeClearWidthMetres'],
            'originalPavingLevelsMetres':[round(min(slab_hits+passage),4),round(max(slab_hits+passage),4)],
            'triangles':triangles,'newImageTextures':0}


def camera_specs():
    result={}
    for name,code,label,eye,look,fov in (
        ('strand-st-clement-danes-garden','CLM','Strand花园弧形石座与种植', (159.9,-171.15,2.55),(170.3,-170.4,.60),56),
        ('strand-st-clement-danes-approach','CAMPUS','St Clement Danes花园与保留步道',(145.5,-191.75,16.7),(168.7,-171.15,1.25),50),
    ):
        web = lambda v: [v[0],v[2],-v[1]]
        result[name]={'code':code,'name':name,'label':label,'context':True,'blenderPosition':list(eye),
                      'blenderTarget':list(look),'view':{'position':web(eye),'target':web(look),'fov':fov}}
    return result


def build():
    scene=open_base()
    fingerprints={n:object_fingerprint(scene.objects[n]) for n in PROTECTED}
    for key,(color,roughness,metallic) in PALETTE.items():
        simple_material(PREFIX+key,color,roughness)
        shader=bpy.data.materials[PREFIX+key].node_tree.nodes['Principled BSDF']
        shader.inputs['Metallic'].default_value=metallic
    batches=tuple(MeshBatch(name) for name in NAMES)
    features=[]
    for idx,bed in enumerate(plan()['beds']):
        _, length, slats, arms=bed_meshes(bed,idx,*batches)
        features.append({'name':bed['name'],'estimatedStoneRunMetres':length,'slats':slats,'armLoops':arms})
    objects=[b.finish() for b in batches]
    for obj in objects:
        del obj['sourceCrossings']
        obj['destinationCollection']=COLLECTION
        obj['dimensionStatus']='Photographs and mapped site anchors, estimated component dimensions'
    fit=verify_fit()
    assert all(object_fingerprint(scene.objects[name]) == digest for name,digest in fingerprints.items())
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(objects),fake_user=True,compress=True)
    cameras=camera_specs()
    write(OUT/'audit.json',{'version':332,'building':'SITE','destinationCollection':COLLECTION,
         'baselineSha256':BASE_SHA,'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
         'addedObjects':list(NAMES),'archivedObjects':[],'changedObjects':[],
         'addedFingerprints':{o.name:object_fingerprint(o) for o in objects},'protectedFingerprints':fingerprints,
         'replacementMaterialBindings':{o.name:[m.name for m in o.data.materials] for o in objects},
         'newMaterialGraphs':{m.name:material_fingerprint(m) for o in objects for m in o.data.materials},
         'sourceHashes':source_hashes(),'sources':read(DATA/'sources.json')['references'],
         'fit':fit,'features':features,'cameras':cameras,
         'scope':'Two curved Whitbed Portland stone seats with teak-finished iroko slats, copper retaining edge and planted beds on the St Clement Danes garden approach.',
         'limitations':[
            'The two beds and their furniture are a photographic estimate between mapped church, memorial, trees and path anchors. Some inner shapes are obscured in the aerial images. Arc lengths, join layouts and planting are estimated, not surveyed.',
            'The 2025 council award confirms the park and the 2026-retrieved material establishes map context. These sources do not date the photography to 2026 or certify current access during church works.',
            'The detail preserves the verified model paving datum, trees, church and surrounding roads. Missing sculpture and temporary event fittings are outside this component.'
         ],'gallerySuggestions':[{key:v[key] for key in ('code','name','label','context','view')} for v in cameras.values()]})
    print('STRAND332_BUILT',fit,features,flush=True)


def render_comparisons(objects,cameras):
    source=activate()
    scene=bpy.data.scenes.new('Strand garden review')
    for obj in source.objects:
        if obj.type != 'MESH' or obj.hide_render or obj.hide_get():
            continue
        corners=[obj.matrix_world@Vector(p) for p in obj.bound_box]
        if any(all(min(p[i] for p in corners)<spec['blenderTarget'][i]+48 and
                   max(p[i] for p in corners)>spec['blenderTarget'][i]-48 for i in (0,1)) for spec in cameras.values()):
            scene.collection.objects.link(obj)
    lens=bpy.data.cameras.new('Strand garden lens')
    lens.sensor_fit='VERTICAL'
    camera=bpy.data.objects.new('Strand garden camera',lens)
    scene.collection.objects.link(camera)
    scene.camera=camera
    scene.render.engine='BLENDER_WORKBENCH'
    scene.display.shading.light='STUDIO'
    scene.display.shading.color_type='MATERIAL'
    scene.display.shading.show_cavity=True
    scene.display.shading.cavity_type='BOTH'
    scene.display.shading.show_shadows=True
    scene.world=bpy.data.worlds.new('Strand exterior daylight')
    scene.world.color=(.48,.59,.67)
    scene.display.shading.background_type='WORLD'
    scene.view_settings.view_transform='Standard'
    scene.view_settings.exposure=.66
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=1080,810,100
    scene.render.image_settings.file_format='PNG'
    bpy.context.window.scene=scene
    views={}
    for name,spec in cameras.items():
        camera.location=spec['blenderPosition']
        camera.rotation_euler=(Vector(spec['blenderTarget'])-camera.location).to_track_quat('-Z','Y').to_euler()
        lens.angle_y=math.radians(spec['view']['fov'])
        for state in ('before','after'):
            for obj in objects:
                obj.hide_render=(state=='before')
            image=OUT/f'{state}-{name}.png'
            scene.render.filepath=str(image)
            bpy.ops.render.render(write_still=True,scene=scene.name)
            views[image.relative_to(ROOT).as_posix()]=sha(image)
    assert len(set(views.values())) == 4
    return views


def review():
    audit=read(OUT/'audit.json')
    assert audit['componentSha256']==sha(COMPONENT)
    assert audit['baselineSha256']==BASE_SHA and audit['sourceHashes']==source_hashes()
    scene=open_base()
    with bpy.data.libraries.load(str(COMPONENT),link=False) as (available,loaded):
        assert set(available.objects)==set(NAMES)
        loaded.objects=list(NAMES)
    for obj in loaded.objects:
        bpy.data.collections[COLLECTION].objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name],obj.name
    fit=verify_fit()
    assert fit==audit['fit']
    assert all(object_fingerprint(scene.objects[n])==d for n,d in audit['protectedFingerprints'].items())
    assert all(material_fingerprint(bpy.data.materials[n])==d for n,d in audit['newMaterialGraphs'].items())
    views=render_comparisons(loaded.objects,audit['cameras'])
    write(OUT/'fresh-process-verification.json',{
        'status':'passed-strand-public-realm-reopen','freshBlenderProcess':True,
        'baselineSha256':BASE_SHA,'componentSha256':sha(COMPONENT),'fit':fit,'views':views})
    print('STRAND332_REOPEN',fit,flush=True)


if __name__ == '__main__':
    build()

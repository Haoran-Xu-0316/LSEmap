"""Model the Plaza Café entrance and the seating visible through its glazing."""
from collections import Counter
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_cow_exterior255 import components, face_records
from refine_cowdray_shopfront333 import block
from refine_lakatos_frontages334 import surface_tree
from refine_lrb_exterior178 import RING
from refine_portsmouth_exterior207 import material_fingerprint
from refine_watkins_join335 import BASE, BASE_SHA, DATA

OUT = ROOT/'result/blender/plaza-cafe335'
COMPONENT = OUT/'component.blend'
COLLECTION = 'LRB_EXTERIOR'
PROOF_STATUS = 'passed-plaza-cafe-exterior-reopen'
PREFIX = 'LRB335_CAFE_'
GLAZING = 'LRB_EXTERIOR178_plaza_single_panes'
STEEL = 'LRB_NEXT_PLAZA155_steel'
SILVER = 'LRB_NEXT_PLAZA155_silver'
OAK = 'LRB_NEXT_PLAZA155_oak'
ARCHIVED = (GLAZING,STEEL,SILVER,OAK)
FRAME_MATERIAL = 'LRB_NEXT_LRB_NEXT_PLAZA155_steel'
GLASS_MATERIAL = PREFIX+'neutral_pavilion_glass'
GLASS_OPACITY = .22
METAL_MATERIAL = 'LRB_NEXT_LRB_NEXT_PLAZA155_silver'
PAVING_MATERIAL = 'SITE172_SITE_V47_slab_2_Watkins.001'
LIP = .12
GLASS_DOOR_HEIGHT = 2.275
DOOR_WIDTH = 1.00
RAMP_RUN = 1.43
FLOOR_HEIGHT = .05
TABLE_STATIONS = (1.48,3.71,5.94,8.17)


class PavilionSide:
    def __init__(self,index,z=0.):
        self.origin = Vector((*RING[index],z))
        edge = Vector((*RING[(index+1)%len(RING)],z))-self.origin
        self.length = edge.length
        self.along = edge.normalized()
        self.out = Vector((-self.along.y,self.along.x,0))
        self.matrix = Matrix(((self.along.x,self.out.x,0,self.origin.x),
                              (self.along.y,self.out.y,0,self.origin.y),
                              (0,0,1,z),(0,0,0,1)))

    def world(self,x,y,z):
        return self.origin+self.along*x+self.out*y+Vector((0,0,z))

    def local(self,point):
        relative=point-self.origin
        return relative.dot(self.along),relative.dot(self.out),relative.z


def visible_finish(g,key,label,colour,roughness,metallic=0.):
    material = g.materials.get(key)
    if material and material.users==0:
        bpy.data.materials.remove(material)
    material=bpy.data.materials.new(g.prefix+label)
    material.use_nodes=True
    material.diffuse_color=(*colour,1)
    shader=material.node_tree.nodes['Principled BSDF']
    shader.inputs['Base Color'].default_value=material.diffuse_color
    shader.inputs['Roughness'].default_value=roughness
    shader.inputs['Metallic'].default_value=metallic
    g.materials[key]=material
    return material


def bind_finish(g,key,name):
    previous=g.materials.get(key)
    if previous and previous.users==0:
        bpy.data.materials.remove(previous)
    g.materials[key]=bpy.data.materials[name]


def seating(g):
    """Timber bench, rectangular tables and warm plywood chairs along the long pane."""
    block(g,'window_bench_seat','oak',.61,9.37,-.54,-.155,.451,.489)
    block(g,'window_bench_back','oak',.61,9.37,-.198,-.13,.49,.70)
    for x in (1.03,2.52,4.01,5.50,6.99,8.48):
        g.box('window_bench_supports','frame',(x,-.34,.23),(.046,.28,.46))
    for x in TABLE_STATIONS:
        g.prism('rectangular_beech_tabletops','oak',[
            (x-.362,-.817),(x+.362,-.817),(x+.391,-.846),(x+.391,-1.405),
            (x+.362,-1.434),(x-.362,-1.434),(x-.391,-1.405),(x-.391,-.846)],.723,.035)
        g.box('table_pedestals','frame',(x,-1.126,.37),(.057,.057,.72))
        g.box('table_feet','frame',(x,-1.126,.018),(.44,.065,.032))
        g.box('table_feet','frame',(x,-1.126,.018),(.065,.40,.032))
        y=-1.81
        g.prism('plywood_chair_seats','oak',[
            (x-.173,y-.16),(x+.173,y-.16),(x+.202,y-.121),(x+.194,y+.14),
            (x+.158,y+.17),(x-.158,y+.17),(x-.194,y+.14),(x-.202,y-.121)],.435,.024)
        g.box('plywood_chair_back','oak',(x,y-.17,.67),(.369,.026,.285))
        for direction in (-1,1):
            dx=direction*.145
            g.tube('bright_chair_underframes','metal',(x+dx,y+.132,.443),(x+direction*.181,y+.181,.021),.013)
            g.tube('bright_chair_underframes','metal',(x+dx,y-.116,.443),(x+direction*.181,y-.190,.021),.013)
            g.tube('bright_chair_underframes','metal',(x+dx,y-.111,.444),(x+dx,y-.174,.719),.011)


def attach(geometry,side):
    objects=geometry.finish()
    for obj in objects:
        obj.data.transform(side.matrix)
        obj.data.update()
        obj['buildingCode']='LRB'
    return objects


def plane_mesh(name,vertices,faces,material):
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.materials.append(bpy.data.materials[material])
    mesh.update()
    layer=mesh.uv_layers.new(name='MetricSurface')
    horizontal=all(face.normal.z>.9 for face in mesh.polygons)
    for loop in mesh.loops:
        point=mesh.vertices[loop.vertex_index].co
        layer.data[loop.index].uv=(point.x,point.y if horizontal else point.z)
    obj=bpy.data.objects.new(name,mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    obj['buildingCode']='LRB'
    return obj


def build_door(side):
    assert 1.31<side.length<1.32
    centre=side.length/2
    a,b=centre-DOOR_WIDTH/2,centre+DOOR_WIDTH/2
    g=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    bind_finish(g,'frame',FRAME_MATERIAL)
    bind_finish(g,'metal',METAL_MATERIAL)
    for left,right in ((a-.046,a),(b,b+.046)):
        block(g,'recessed_door_jamb','frame',left,right,-.065,.061,LIP,2.89)
    for left,right in ((a+.012,a+.068),(b-.068,b-.012)):
        block(g,'single_leaf_stiles','frame',left,right,-.011,.037,LIP+.011,GLASS_DOOR_HEIGHT)
    for z0,z1 in ((LIP+.011,LIP+.122),(GLASS_DOOR_HEIGHT-.061,GLASS_DOOR_HEIGHT)):
        block(g,'single_leaf_rails','frame',a+.012,b-.012,-.014,.044,z0,z1)
    block(g,'overdoor_transom','frame',a-.045,b+.045,-.058,.065,GLASS_DOOR_HEIGHT,GLASS_DOOR_HEIGHT+.074)
    for left,right in ((.038,a),(b,side.length-.038)):
        block(g,'return_window_sills','frame',left,right,-.062,.063,LIP,.18)
    handle_x=b-.126
    for z in (.925,1.27):
        g.tube('single_leaf_pull_handle','metal',(handle_x,.04,z),(handle_x,.108,z),.012)
    g.tube('single_leaf_pull_handle','metal',(handle_x,.108,.925),(handle_x,.108,1.27),.014)
    objects=attach(g,side)
    panes=(
        (a+.066,b-.066,LIP+.12,GLASS_DOOR_HEIGHT-.058),
        (.043,a-.045,.177,2.863),(b+.045,side.length-.043,.177,2.863),
        (a-.047,b+.047,GLASS_DOOR_HEIGHT+.072,2.869),
    )
    assert all(right>left and top>bottom for left,right,bottom,top in panes)
    points,faces=[],[]
    for left,right,low,high in panes:
        i=len(points)
        points.extend(side.world(x,.026,z) for x,z in ((left,low),(left,high),(right,high),(right,low)))
        faces.append((i,i+1,i+2,i+3))
    glass=plane_mesh(PREFIX+'clear_single_leaf_and_toplight',points,faces,GLASS_MATERIAL)
    assert all(face.normal.dot(side.out)>.999 for face in glass.data.polygons)
    objects.append(glass)
    low,high=.057,side.length-.057
    vertices=[side.world(x,d,LIP+(FLOOR_HEIGHT-LIP)*d/RAMP_RUN)
              for x,d in ((low,0.),(high,0.),(high,RAMP_RUN),(low,RAMP_RUN))]
    ramp=plane_mesh(PREFIX+'stone_entrance_approach',vertices,[(0,1,2,3)],PAVING_MATERIAL)
    objects.append(ramp)
    return objects


def retaining_mesh(source,face_ids):
    prior=face_records(source)
    intact=Counter(face for i,face in enumerate(prior) if i not in face_ids)
    assert 0<len(face_ids)<len(prior)
    obj=source.copy()
    obj.data=source.data.copy()
    obj.name=obj.data.name=PREFIX+'retained_'+source.name
    obj['originalObject'],obj['webGeometrySource']=source.name,geometry_policy_name(source)
    bm=bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm,geom=[bm.faces[i] for i in face_ids],context='FACES')
    bm.to_mesh(obj.data)
    bm.free()
    bpy.data.collections[COLLECTION].objects.link(obj)
    assert Counter(face_records(obj))==intact,source.name
    return obj


def facade_cuts():
    short,previous=PavilionSide(2),PavilionSide(0)
    glass=bpy.data.objects[GLAZING]
    panes=[]
    for face in glass.data.polygons:
        points=[short.local(glass.matrix_world@glass.data.vertices[i].co) for i in face.vertices]
        if all(0<x<short.length and abs(y)<.025 and .135<z<2.885 for x,y,z in points):
            panes.append(face.index)
    assert len(panes)==1,panes
    frames=bpy.data.objects[STEEL]
    frame_vertices=set()
    for part in components(frames):
        positions=[frames.matrix_world@frames.data.vertices[i].co for i in part]
        arrived=[short.local(p) for p in positions]
        original=[previous.local(p) for p in positions]
        sill=(all(-.005<x<short.length+.005 and abs(y)<.071 and .114<z<.195 for x,y,z in arrived)
              and max(v[0] for v in arrived)-min(v[0] for v in arrived)>1.29)
        fake=(all(abs(x-previous.length/2)<.598 and abs(y)<.075 and .11<z<2.72 for x,y,z in original)
              and max(v[2] for v in original)>2.57)
        if sill or fake:
            frame_vertices.update(part)
    frame_cuts=[face.index for face in frames.data.polygons if set(face.vertices)<=frame_vertices]
    assert len(frame_cuts)==24,(len(frame_cuts),len(frame_vertices))
    metal=bpy.data.objects[SILVER]
    metal_cuts=[face.index for face in metal.data.polygons
                if max((metal.matrix_world@metal.data.vertices[i].co).z for i in face.vertices)<1.22]
    assert len(metal_cuts)>24
    return ((glass,panes),(frames,frame_cuts),(metal,metal_cuts))


def verify_fit():
    side=PavilionSide(2)
    assert all(bpy.data.objects[name].hide_render for name in ARCHIVED)
    owned=[obj for obj in bpy.data.collections[COLLECTION].objects if obj.name.startswith(PREFIX) and not obj.hide_render]
    glass=bpy.data.materials[GLASS_MATERIAL]
    assert glass['webOpacity']==GLASS_OPACITY
    assert list(bpy.data.objects[PREFIX+'retained_'+GLAZING].data.materials)==[glass]
    trees,owners=surface_tree(owned)
    count=0
    for x in (side.length/2-.272,side.length/2,side.length/2+.272):
        for z in (.42,.84,1.45,1.87,2.09,2.62):
            _,_,index,_=trees.ray_cast(side.world(x,.85,z),-side.out,1.2)
            assert index is not None and owners[index][0]==PREFIX+'clear_single_leaf_and_toplight',(x,z,index)
            count+=1
    ramp,_=surface_tree([bpy.data.objects[PREFIX+'stone_entrance_approach']])
    support,_=surface_tree([bpy.data.objects['SITE296_Watkins_diagonal_granite_courses']])
    heights=[]
    for offset in (.05,.35,.73,1.06,1.40):
        point=side.world(side.length/2,offset,.24)
        hit,_,_,_=ramp.ray_cast(point,(0,0,-1),.22)
        ground,_,_,_=support.ray_cast(point,(0,0,-1),.22)
        assert hit is not None and (ground is None or hit.z>ground.z),offset
        heights.append(round(hit.z,5))
    assert heights[0]>.114 and heights[-1]<.053
    for obj in owned:
        obj.data.calc_loop_triangles()
    triangles=sum(len(obj.data.loop_triangles) for obj in owned if not obj.get('originalObject'))
    assert triangles<1800,triangles
    return {'clearDoorMetres':DOOR_WIDTH,'glazingSamples':count,'glazingOpacity':GLASS_OPACITY,'thresholdSamplesMetres':heights,
            'visibleTableGroups':len(TABLE_STATIONS),'newTriangles':triangles,'textures':0}


def gallery():
    north,door=PavilionSide(1),PavilionSide(2)
    def web(point):
        return [point.x,point.z,-point.y]
    return [{
        'code':'LRB','name':'plaza-cafe-watkins-entrance','label':'Plaza Café黑框玻璃和凹入门口','context':True,
        'view':{'position':web(north.world(8.3,6.0,2.23)),'target':web(north.world(8.7,-.21,1.63)),'fov':52}
    },{
        'code':'LRB','name':'plaza-cafe-step-free-threshold','label':'Plaza Café门槛与广场石板','context':True,
        'view':{'position':web(door.world(.59,2.47,1.31)),'target':web(door.world(.66,.12,.77)),'fov':52}
    }]


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    before={name:object_fingerprint(bpy.data.objects[name]) for name in ARCHIVED}
    materials=set(bpy.data.materials.keys())
    seats=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    glazing=visible_finish(seats,'glass','neutral_pavilion_glass',(.56,.66,.64),.125)
    shader=glazing.node_tree.nodes['Principled BSDF']
    shader.inputs['Transmission Weight'].default_value=.13
    shader.inputs['Alpha'].default_value=GLASS_OPACITY
    glazing['webOpacity']=GLASS_OPACITY
    owned=[retaining_mesh(obj,faces) for obj,faces in facade_cuts()]
    owned[0].data.materials[0]=glazing
    owned.extend(build_door(PavilionSide(2)))
    visible_finish(seats,'oak','warm_oiled_beech',(.58,.315,.116),.55)
    bind_finish(seats,'frame',FRAME_MATERIAL)
    bind_finish(seats,'metal',METAL_MATERIAL)
    seating(seats)
    owned.extend(attach(seats,PavilionSide(1,LIP)))
    for name in ARCHIVED:
        obj=bpy.data.objects[name]
        obj.hide_render=True
        set_layer_hidden(obj,True)
        assert object_fingerprint(obj)==before[name]
    bpy.context.view_layer.update()
    fit=verify_fit()
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(owned),fake_user=True,compress=True)
    evidence=read(DATA)
    refs=[evidence['references'][i] for i in (1,3,4)]
    mapped={mat.name:material_fingerprint(mat) for obj in owned for mat in obj.data.materials}
    write(OUT/'audit.json',{
        'version':335,'building':'LRB','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
        'componentPath':COMPONENT.relative_to(ROOT).as_posix(),'componentSha256':sha(COMPONENT),
        'addedObjects':[o.name for o in owned],'archivedObjects':list(ARCHIVED),'changedObjects':[],
        'addedFingerprints':{o.name:object_fingerprint(o) for o in owned},
        'replacementMaterialBindings':{o.name:list(o.data.materials.keys()) for o in owned},
        'newMaterialGraphs':{k:v for k,v in mapped.items() if k not in materials},
        'reusedMaterialGraphs':{k:v for k,v in mapped.items() if k in materials},
        'sourceHashes':{str(p.relative_to(ROOT)):sha(p) for p in [Path(__file__),DATA,*(ROOT/r['path'] for r in refs)]},
        'sources':refs,'limitations':evidence['limitations'],'scope':'Recessed entry, single glazed door and the visible 2024 seating.',
        'fit':fit,'gallerySuggestions':gallery(),
    })
    print('PLAZA_CAFE335_EXTERIOR',fit,flush=True)


def render_views(scene, presets, directory, prefix=''):
    scene.world=bpy.data.worlds.new(scene.name+'_sky')
    scene.world.use_nodes=True
    background=scene.world.node_tree.nodes['Background']
    background.inputs[0].default_value,background.inputs[1].default_value=(.78,.864,1,1),.72
    light=bpy.data.objects.new(scene.name+'_sun',bpy.data.lights.new(scene.name+'_sun','SUN'))
    scene.collection.objects.link(light)
    light.data.energy,light.data.angle=1.55,.24
    light.rotation_euler=Vector((.17,-.60,-.78)).to_track_quat('-Z','Y').to_euler()
    camera=bpy.data.objects.new(scene.name+'_camera',bpy.data.cameras.new(scene.name+'_camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=12,True
    scene.render.resolution_x,scene.render.resolution_y=1080,790
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    images={}
    for preset in presets:
        view=preset['view']
        x,y,z=view['position']
        camera.location=(x,-z,y)
        x,y,z=view['target']
        camera.rotation_euler=(Vector((x,-z,y))-camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.angle_y=math.radians(view['fov'])
        path=directory/(prefix+preset['name']+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        images[path.relative_to(ROOT).as_posix()]=sha(path)
    bpy.data.objects.remove(light,do_unlink=True)
    bpy.data.objects.remove(camera,do_unlink=True)
    return images


def review():
    claim=read(OUT/'audit.json')
    assert sha(COMPONENT)==claim['componentSha256'] and sha(BASE)==BASE_SHA
    assert all(sha(ROOT/path)==digest for path,digest in claim['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    scene=bpy.data.scenes.new('CAFE335_exterior_review')
    before={name:object_fingerprint(bpy.data.objects[name]) for name in ARCHIVED}
    for obj in bpy.data.scenes['00_CAMPUS_COMPLETE'].objects:
        if obj.type!='MESH' or obj.hide_render:
            continue
        if obj.name.startswith(('LRB_NEXT_PLAZA155_','LRB_EXTERIOR178_plaza_')):
            scene.collection.objects.link(obj)
        elif obj.name.startswith(('SITE','GROUND','STREET')):
            points=[obj.matrix_world@Vector(p) for p in obj.bound_box]
            if all(min(p[i] for p in points)<hi and max(p[i] for p in points)>lo
                   for i,lo,hi in ((0,42,71),(1,-31,-10),(2,-.2,.5))):
                scene.collection.objects.link(obj)
    bpy.context.window.scene=scene
    presets=claim['gallerySuggestions']
    views=render_views(scene,presets,OUT,'before-')
    with bpy.data.libraries.load(str(COMPONENT)) as (library,incoming):
        assert set(library.objects)==set(claim['addedObjects'])
        incoming.objects=claim['addedObjects']
    for obj in incoming.objects:
        for index,name in enumerate(claim['replacementMaterialBindings'][obj.name]):
            obj.data.materials[index]=bpy.data.materials[name]
        bpy.data.collections[COLLECTION].objects.link(obj)
        scene.collection.objects.link(obj)
        assert object_fingerprint(obj)==claim['addedFingerprints'][obj.name]
    for name,digest in before.items():
        obj=bpy.data.objects[name]
        obj.hide_render=True
        set_layer_hidden(obj,True)
        assert object_fingerprint(obj)==digest
    bpy.context.view_layer.update()
    assert verify_fit()==claim['fit']
    views.update(render_views(scene,presets,OUT))
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':claim['componentSha256'],'fit':claim['fit'],'views':views,
    })
    print('PLAZA_CAFE335_EXTERIOR_REOPENED',flush=True)


if __name__=='__main__':
    build()

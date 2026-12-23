"""Correct the photographed transition from Coopers to No. 50 Portsmouth Street."""

from collections import namedtuple
from math import cos, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_campus299 import verify_model_integration
from integrate_exterior_round194 import geometry_policy_name, integrate, object_fingerprint, set_layer_hidden, update_scene
from refine_51l_lincoln_fanlights320 import face_signatures
from refine_cow_exterior255 import components
from refine_cowdray_shopfront333 import block
from refine_fifty_lincoln_frontage315 import Frontage, OUTWARD, RIGHT, point
from refine_lincoln_frontages339 import FIFTY, LEAVES, finish_world, gallery_view, local_fifty, loft, part_bounds, visible_meshes
from refine_plaza_cafe335 import bind_finish, render_views
from refine_portsmouth_exterior207 import material_fingerprint
from refine_stc_entrance294 import ray_tree
from refine_shf_front_glazing317 import triangles

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'result/blender/v339-verified/LSE_campus_detailed_v339.blend'
BASE_SHA = '845ed062c0a874032dedf73da3053dee652cb701d10beea2941df7e529ae9d15'
BASE_PROOF = BASE.parent/'stage339'
NATIVE = BASE.parent.with_name('v340-verified')
OUTPUT = NATIVE/'stage340'
DESTINATION = NATIVE/'LSE_campus_detailed_v340.blend'

COOPERS = '49L_EXTERIOR'
GLASS = 'GLASS181_49L_NEXT_GLAZING_street_window_panes'
PIERS = '49L312_revised_49L_NEXT_SHARED50_D5_masonry_piers_cream'
SHUTTER_FRAME = '49L_NEXT_SHARED50_D5_shutter_frame_white'
SHUTTER_LOUVRE = '49L_NEXT_SHARED50_D5_shutter_louvre_shutter'
APERTURE_BATCHES = (
    GLASS, '49L_NEXT_retained_window_frame_white', '49L_NEXT_retained_sash_rail_white',
    '49L_NEXT_retained_V16_glazing_seal', '49L_NEXT_retained_V16_reveal_bead',
    '49L_NEXT_retained_V16_sill_end_joint', '49L_NEXT_retained_V16_timber_weatherboard',
    '49L_NEXT_retained_V17_head_lining', '49L_NEXT_retained_V17_inner_sash_stop',
    '49L_NEXT_retained_V17_parting_groove', '49L_NEXT_retained_V17_sash_box_lining',
    '49L_NEXT_retained_V17_sill_apron', '49L_NEXT_retained_V17_sill_undercut',
    SHUTTER_FRAME, SHUTTER_LOUVRE, PIERS,
)
UPPER_SILL, UPPER_HEAD = 4.30, 6.87
WINDOW_END, PALE_SEAM, BRICK_SEAM = -4.14, -3.301, -2.04
SHUTTER_EDGES = (-5.27, -4.177)
LEFT_BRICK = '49L340_red_brick_above_fire_exit'
PALE_PIER = '49L340_pale_end_pier'
NEW_GLASS = '49L340_recessed_window_glass'
SHUTTER = '49L340_horizontal_louvres'
PIPE = '49L340_left_rainwater_pipe'
PIPE_MOUNTS = '49L340_left_rainwater_brackets'
PIPE_ROUTE = (
    (-1.756, .004, 4.110), (-1.773, .156, 4.134), (-1.840, .189, 4.200),
    (-2.025, .190, 4.333), (-2.550, .143, 4.675), (-2.669, .123, 4.797),
    (-2.690, .118, 4.933), (-2.690, .118, 6.750), (-2.690, .074, 6.831),
    (-2.690, .009, 6.853),
)
PIPE_R = .047

ORIGINAL_TREAD = '50L_D5_portal72_step'
THRESHOLD = '50L340_continuous_stone_threshold'
BACK_EDGE, THRESHOLD_TOP = -.228, .26
NOSINGS = '50L305_rolled_tread_nosings'
UP = Vector((0, 0, 1))

HANDBOOK = 'https://info.lse.ac.uk/staff/divisions/estates-division/Assets/Documents/WEB-150dpi-26-0097-Property-Handbook-web-v11.pdf'
PLANNING = 'https://docs.planning.org.uk/20220826/115/RELXRTRPFZ800/0pnwogrxo2kei759.pdf#page=1'
PLANNING_FILE = 'data/documents/coopers_planning_2022.pdf'
SOURCES = {
    '49L': ((PLANNING_FILE, PLANNING),
            ('data/collections/coopers-frontage312/lse-handbook-page-48.pdf', HANDBOOK+'#page=48'),
            ('data/建筑图片/50L_50 Lincoln_s Inn Fields/01_建筑实拍/exteriors_lse_estate_014.jpg',
             'https://info.lse.ac.uk/staff/divisions/estates-division/lse-estate/lse-estate')),
    '50L': ((PLANNING_FILE, PLANNING),
            ('data/collections/fifty-lincoln-frontage315/handbook-entry-2026.png', HANDBOOK+'#page=28')),
}


def photographed_bay():
    glass = bpy.data.objects[GLASS]
    panes = []
    for part in components(glass):
        x, d, z = part_bounds(glass, part)
        if -5.60 < x[1] < -5.50 and -.22 < d[0] < -.16 and abs(z[0]-UPPER_SILL) < .0001:
            panes.append(x)
    assert len(panes)==1, panes
    return panes[0]


def selected_parts(source, original_left):
    remove, cut = set(), set()
    for part in components(source):
        (x0,x1),(d0,d1),(z0,z1) = part_bounds(source, part)
        if not (d0 > -.27 and d1 < .12 and z0 >= 4.12 and z1 <= 6.94):
            continue
        if source.name == PIERS:
            if abs(x0+5.5568) < .001 and abs(x1+3.9676) < .001:
                remove.update(part)
            if abs(x0+2.318) < .001 and abs(x1+1.5232) < .001:
                cut.update(part)
        elif source.name in (SHUTTER_FRAME, SHUTTER_LOUVRE):
            if x0 > -5.55 and x1 <= -1.71:
                remove.update(part)
        elif x0 > original_left-.095 and x1 < -2.23:
            remove.update(part)
    assert remove, source.name
    assert bool(cut)==(source.name==PIERS)
    return remove, cut


def replacement(source, name, collection):
    copy = source.copy()
    copy.data = source.data.copy()
    copy.name = copy.data.name = name
    copy['originalObject'] = source.name
    copy['webGeometrySource'] = geometry_policy_name(source)
    bpy.data.collections[collection].objects.link(copy)
    return copy


def clip_existing_copes(mesh, vertices, source):
    faces = [face for face in mesh.faces if all(vertex in vertices for vertex in face.verts)]
    edges = {edge for face in faces for edge in face.edges}
    plane = source.matrix_world.inverted() @ point(BRICK_SEAM,0,0)
    normal = source.matrix_world.to_3x3().transposed() @ RIGHT
    result = bmesh.ops.bisect_plane(mesh, geom=[*vertices,*edges,*faces], dist=.00002,
                                    plane_co=plane, plane_no=normal, clear_inner=True)
    boundary = [edge for edge in result['geom_cut'] if isinstance(edge,bmesh.types.BMEdge)
                and edge.is_valid and edge.is_boundary]
    if boundary:
        fills = bmesh.ops.holes_fill(mesh,edges=boundary,sides=0)['faces']
        assert fills
        for face in fills:
            face.material_index=0


def strip_false_openings(original_left):
    retained = []
    for index,name in enumerate(APERTURE_BATCHES):
        source = bpy.data.objects[name]
        remove, cut = selected_parts(source,original_left)
        copy = replacement(source, f'49L340_retained_{index:02d}', COOPERS)
        mesh = bmesh.new()
        mesh.from_mesh(copy.data)
        mesh.verts.ensure_lookup_table()
        discarded = {mesh.verts[i] for i in remove}
        clipped = {mesh.verts[i] for i in cut}
        expected = face_signatures(mesh,discarded|clipped)
        bmesh.ops.delete(mesh,geom=list(discarded),context='VERTS')
        if clipped:
            clip_existing_copes(mesh,clipped,source)
        result = face_signatures(mesh)
        assert not expected-result, source.name
        if not clipped:
            assert expected==result, source.name
        mesh.to_mesh(copy.data)
        mesh.free()
        copy.data.update()
        retained.append(copy)
    return retained


def window_and_piers(geometry, left):
    block(geometry,'red_brick_above_fire_exit','red_brick',PALE_SEAM,BRICK_SEAM,-.243,.005,UPPER_SILL,UPPER_HEAD)
    block(geometry,'pale_end_pier','pale_brick',WINDOW_END,PALE_SEAM,-.243,.006,UPPER_SILL,UPPER_HEAD)
    block(geometry,'raised_pilaster','painted_stone',WINDOW_END+.026,PALE_SEAM-.034,-.007,.112,4.105,6.87)
    block(geometry,'pilaster_foot','painted_stone',WINDOW_END-.028,PALE_SEAM+.024,.012,.177,3.883,4.105)
    block(geometry,'sash_lining','painted_stone',left,WINDOW_END,-.181,.056,UPPER_SILL,UPPER_SILL+.067)
    block(geometry,'sash_lining','painted_stone',left,WINDOW_END,-.181,.055,UPPER_HEAD-.062,UPPER_HEAD)
    for low, high in ((left,left+.065),(WINDOW_END-.065,WINDOW_END)):
        block(geometry,'sash_lining','painted_stone',low,high,-.181,.054,
              UPPER_SILL+.067,UPPER_HEAD-.062)
    block(geometry,'sash_rail','painted_stone',left+.065,WINDOW_END-.065,-.135,.017,5.518,5.576)
    block(geometry,'recessed_window_glass','glass_shell',left+.062,WINDOW_END-.062,-.190,-.152,
          UPPER_SILL+.064,UPPER_HEAD-.059)
    for a,b in ((SHUTTER_EDGES[0], SHUTTER_EDGES[0]+.043),(SHUTTER_EDGES[1]-.043,SHUTTER_EDGES[1])):
        block(geometry,'louvre_stiles','painted_stone',a,b,.034,.095,UPPER_SILL+.027,UPPER_HEAD-.032)
    for floor in (UPPER_SILL+.027,UPPER_HEAD-.078):
        block(geometry,'louvre_stiles','painted_stone',SHUTTER_EDGES[0]+.043,SHUTTER_EDGES[1]-.043,
              .035,.094,floor,floor+.046)
    for row in range(22):
        height=UPPER_SILL+.104+row*.109
        geometry.box('horizontal_louvres','louvre',
                     (sum(SHUTTER_EDGES)/2,.063,height),
                     (SHUTTER_EDGES[1]-SHUTTER_EDGES[0]-.086,.058,.028))


def swept_pipe(geometry):
    centers = [Vector(item) for item in PIPE_ROUTE]
    vertices = []
    for index, center in enumerate(centers):
        axis=(centers[min(index+1,len(centers)-1)]-centers[max(index-1,0)]).normalized()
        across=axis.cross(Vector((0,1,0))).normalized()
        toward=axis.cross(across).normalized()
        for j in range(10):
            angle=j*tau/10
            vertices.append(tuple(center+PIPE_R*(across*cos(angle)+toward*sin(angle))))
    geometry.add('left_rainwater_pipe','iron',vertices,
                 [tuple(reversed(face)) for face in loft(len(centers),10)])
    for height in (5.12,6.13):
        geometry.tube('left_rainwater_brackets','iron',(-2.690,-.004,height),
                      (-2.690,.118,height),.016)
        geometry.tube('left_rainwater_brackets','iron',(-2.690,.118,height-.019),
                      (-2.690,.118,height+.019),.054)


def build_coopers():
    previous_left, _ = photographed_bay()
    kept = strip_false_openings(previous_left)
    geometry=RoomGeometry(bpy.data.collections[COOPERS],'49L340_')
    for key,name in (
        ('red_brick','50L315_brick_02'), ('pale_brick','49L312_brick'),
        ('painted_stone','49L_NEXT_COOPERS_white.001'), ('louvre','49L_NEXT_COOPERS_shutter.001'),
        ('glass_shell',bpy.data.objects[GLASS].data.materials[1].name),
        ('iron','50L339_painted_cast_iron'),
    ):
        bind_finish(geometry,key,name)
    window_and_piers(geometry,previous_left)
    swept_pipe(geometry)
    created=finish_world(geometry,point,-1)
    return [*kept,*created]


def build_threshold():
    original=bpy.data.objects[ORIGINAL_TREAD]
    copy=replacement(original,THRESHOLD,FIFTY)
    upper=[part for part in components(original) if abs(part_bounds(original,part)[2][1]-THRESHOLD_TOP)<.00001]
    assert len(upper)==1
    depth=part_bounds(original,upper[0])[1][0]
    shift=copy.matrix_world.inverted().to_3x3() @ (OUTWARD*(BACK_EDGE-depth))
    indices=[index for index in upper[0]
             if abs(local_fifty(copy.matrix_world@copy.data.vertices[index].co)[1]-depth)<.00001]
    assert len(indices)==4
    for index in indices:
        copy.data.vertices[index].co += shift
    mesh=bmesh.new()
    mesh.from_mesh(copy.data)
    bmesh.ops.recalc_face_normals(mesh,faces=list(mesh.faces))
    mesh.to_mesh(copy.data)
    mesh.free()
    copy.data.update()
    return [copy]


def check_coopers():
    facade=Frontage(visible_meshes(COOPERS)+visible_meshes(FIFTY))
    solid=Frontage([obj for obj in visible_meshes(COOPERS) if obj.name not in (PIPE,PIPE_MOUNTS)])
    former=[]
    for x in (-3.20,-3.0,-2.45,-2.24):
        for height in (4.46,5.06,6.06,6.65):
            obj,_,d=solid.trace(x,height)
            assert obj is not None and obj.name==LEFT_BRICK and abs(d-.005)<.00005,(x,height,obj)
            former.append((x,height))
    glazing=[]
    _,right=photographed_bay()
    assert -5.60<right<-5.50
    for x in (-6.52,-5.62):
        for height in (4.65,5.88,6.55):
            obj,_,d=facade.trace(x,height)
            assert obj and obj.name==NEW_GLASS and abs(d+.152)<.00005,(x,height,obj)
            glazing.append((x,height))
    mounts=ray_tree(bpy.data.objects[PIPE_MOUNTS])
    for height in (5.12,6.13):
        obj,_,d=facade.trace(-2.690,height)
        back=mounts.ray_cast(point(-2.690,-.030,height),OUTWARD,.28)[0]
        support,_,wall=solid.trace(-2.690,height)
        assert obj and obj.name==PIPE_MOUNTS and support and support.name==LEFT_BRICK
        assert back is not None and local_fifty(back)[1]<wall<d
    pipe=ray_tree(bpy.data.objects[PIPE])
    for x,z in ((-2.69,5.34),(-2.69,6.36),(-2.31,4.52),(-1.85,4.21)):
        loc,_,_,_=pipe.ray_cast(point(x,.65,z),-OUTWARD,.8)
        assert loc is not None,(x,z)
    assert len(components(bpy.data.objects[NEW_GLASS]))==1
    profiles=[obj for obj in visible_meshes(COOPERS) if obj.name.startswith('49L340_')]
    new=sum(map(triangles,profiles))
    old=sum(triangles(bpy.data.objects[name]) for name in APERTURE_BATCHES)
    assert -2400<new-old<450,(new,old)
    return {'brickFirstProbes':len(former),'glassFirstProbes':len(glazing),
            'mountedRainwaterBrackets':2,'netTriangles':new-old,'imageTexturesAdded':0}


def check_threshold():
    source=bpy.data.objects[ORIGINAL_TREAD]
    corrected=bpy.data.objects[THRESHOLD]
    assert source.hide_render and not corrected.hide_render
    assert len(components(corrected))==2
    lower=next(part for part in components(source) if part_bounds(source,part)[2][1]<.14)
    assert [tuple(source.data.vertices[i].co) for i in sorted(lower)]==[
        tuple(corrected.data.vertices[i].co) for i in sorted(lower)]
    assert not bpy.data.objects[NOSINGS].hide_render and not bpy.data.objects[LEAVES].hide_render
    previous, tread=ray_tree(source),ray_tree(corrected)
    probes=[]
    for x in (-.68,-.31,.0,.31,.68):
        for depth in (-.208,-.165,-.10,-.031,.13):
            hit,normal,_,_=tread.ray_cast(point(x,depth,.36),-UP,.16)
            assert hit and abs(hit.z-THRESHOLD_TOP)<.00002 and normal.z>.998
            earlier=previous.ray_cast(point(x,depth,.36),-UP,.16)[0]
            if depth<-.021:
                assert earlier is None
            probes.append((x,depth))
    assert tread.ray_cast(point(0,BACK_EDGE-.004,.36),-UP,.16)[0] is None
    return {'continuousTreadProbes':len(probes),'closedGapProbes':20,
            'rearExtensionMetres':.208,'treadLevelMetres':THRESHOLD_TOP,
            'netTriangles':triangles(corrected)-triangles(source)}


def coopers_views():
    return [gallery_view('49L','49l-portsmouth-seam','Coopers百叶窗与50号砖墙交界',
                         point(-1.05,7.38,4.12),point(-2.98,.08,3.51),52)]


def fifty_views():
    return [
        gallery_view('50L','50l-entrance','50号木门与连续石门槛',
                     point(.38,4.56,2.25),point(.03,.03,1.95),54),
        gallery_view('50L','50l-frontage','50号三联窗与两侧落水管',
                     point(-1.55,7.22,4.87),point(-.68,.04,4.55),49),
    ]


Component = namedtuple('Component','code collection build verify_fit archived gallery')
COMPONENTS = (
    Component('49L',COOPERS,build_coopers,check_coopers,APERTURE_BATCHES,coopers_views),
    Component('50L',FIFTY,build_threshold,check_threshold,(ORIGINAL_TREAD,),fifty_views),
)


def build_components():
    assert not DESTINATION.exists() and sha(BASE)==BASE_SHA
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    original_materials=set(bpy.data.materials.keys())
    for item in COMPONENTS:
        directory=OUTPUT/item.code.lower()
        directory.mkdir(parents=True,exist_ok=True)
        package=directory/'component.blend'
        assert not package.exists()
        objects=item.build()
        for obj in objects:
            obj['buildingCode']=item.code
            obj['destinationCollection']=item.collection
        for name in item.archived:
            obj=bpy.data.objects[name]
            assert not obj.hide_render
            obj.hide_render=True
            set_layer_hidden(obj,True)
        update_scene()
        fit=item.verify_fit()
        bpy.data.libraries.write(str(package),set(objects),fake_user=True,compress=True)
        refs=[{'path':path,'url':url,'sha256':sha(ROOT/path)} for path,url in SOURCES[item.code]]
        mats={mat.name:material_fingerprint(mat) for obj in objects for mat in obj.data.materials}
        script=Path(__file__).resolve()
        write(directory/'audit.json',{
            'version':340,'building':item.code,'destinationCollection':item.collection,
            'baselineSha256':BASE_SHA,'componentPath':package.relative_to(ROOT).as_posix(),
            'componentSha256':sha(package),'addedObjects':[obj.name for obj in objects],
            'archivedObjects':list(item.archived),'changedObjects':[],
            'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in objects},
            'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in objects},
            'newMaterialGraphs':{name:state for name,state in mats.items() if name not in original_materials},
            'reusedMaterialGraphs':{name:state for name,state in mats.items() if name in original_materials},
            'sourceHashes':{ref['path']:ref['sha256'] for ref in refs} | {script.relative_to(ROOT).as_posix():sha(script)},
            'sources':refs,'fit':fit,'gallerySuggestions':item.gallery(),
        })
        print(item.code,fit,flush=True)


def accepted_components():
    reports, audits = [], {}
    for item in COMPONENTS:
        path=OUTPUT/item.code.lower()/'audit.json'
        audit=read(path)
        assert audit['building']==item.code and audit['destinationCollection']==item.collection
        assert audit['baselineSha256']==BASE_SHA and not audit['changedObjects']
        assert sha(ROOT/audit['componentPath'])==audit['componentSha256']
        assert all(sha(ROOT/p)==h for p,h in audit['sourceHashes'].items())
        reports.append((item.code,path.relative_to(ROOT).as_posix(),item.collection))
        audits[item.code]=audit
    return reports,audits


def accepted_rooms():
    state=read(BASE_PROOF/'building-refinement.json')
    proof=read(BASE_PROOF/'independent-verification.json')
    assert state['sourceModelSha256']==proof['sourceModelSha256']==BASE_SHA
    rooms=state['retainedIndependentRooms']+state['independentRooms']
    assert {room['collection'] for room in rooms}==set(proof['retainedIndependentRooms'])|set(proof['newIndependentRooms'])
    return state,rooms


def integrate_campus():
    reports,_=accepted_components()
    source,rooms=accepted_rooms()
    integrate(base=BASE,destination=DESTINATION,proof=OUTPUT,reports=reports,baseline_proof=BASE_PROOF,version=340,
              scope='Registered Coopers end window and masonry, fitted the visible left rainwater pipe, and joined the No. 50 threshold to the door.')
    path=OUTPUT/'building-refinement.json'
    record=read(path)
    for key in ('libraryNativeViewRouting','librarySourceArchiveScene'):
        record[key]=source[key]
    record['retainedIndependentRooms']=rooms
    write(path,record)


def verify_campus():
    _,audits=accepted_components()
    _,rooms=accepted_rooms()
    verifiers=[(item.code,item,None) for item in COMPONENTS]
    verify_model_integration(BASE,BASE_SHA,DESTINATION,OUTPUT,verifiers,audits,protected_independent_rooms=rooms)
    proof=read(OUTPUT/'independent-verification.json')
    assert (proof['roomMembershipsProtected'],proof['roomMembershipsAdded'])==(65,0)
    assert not proof['addedImages'] and not proof['linkedPublicInteriors']
    images=render_views(bpy.context.scene,[view for item in COMPONENTS for view in item.gallery()],OUTPUT)
    write(OUTPUT/'native-renders.json',{'sourceModelSha256':sha(DESTINATION),'views':images})


if __name__=='__main__':
    build_components()

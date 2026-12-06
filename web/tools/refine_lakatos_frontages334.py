"""Restore Lakatos's photographed Portugal Street frontage and plaza gable."""
from collections import Counter
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'web/tools'))
from build_room_samples167 import RoomGeometry
from integrate_campus284 import read, sha, write
from integrate_exterior_round194 import geometry_policy_name, object_fingerprint, set_layer_hidden, update_scene
from refine_cow_exterior255 import components, face_records
from refine_cowdray_shopfront333 import block, ribbon
from refine_portsmouth_exterior207 import material_fingerprint

BASE = ROOT/'result/blender/v333-verified/LSE_campus_detailed_v333.blend'
BASE_SHA = 'b2a96de569ce5d6c23312dbb5028761ce94493a3fdd55b675975cb71a4e85654'
SITE = ROOT/'result/blender/site_geometry.json'
DATA = ROOT/'data/collections/lakatos334/sources.json'
OUT = ROOT/'result/blender/lakatos-frontages334'
COMPONENT = OUT/'component.blend'
COLLECTION = 'LAK_EXTERIOR'
PREFIX = 'LAK334_'
PROOF_STATUS = 'passed-lakatos-frontages-reopen'
GROUND_ORIGINALS = (
    'GLASS181_LAK_D5_shop_glass_glass',
    'LAK_D5_shop_fascia_stone',
    'LAK_D5_shop_horizontal_bar_frame',
    'LAK_D5_shop_pilaster_stone',
    'LAK_D5_shop_stone_apron_stone',
    'LAK_D5_shop_vertical_bar_frame',
)
GROUND_CORNICE = 'LAK_D5_cornice_stone'
SLATE_ROOF = 'LAK_NEXT_roof_with_dormer_openings'
DORMER_ORIGINALS = (
    'GLASS181_LAK_D5_dormer_glass_glass',
    'LAK_D5_dormer_glazing_bar_frame',
    'LAK_D5_dormer_jamb_stone',
    'LAK_D5_dormer_mullion_frame',
    'LAK_D5_dormer_rail_frame',
    'LAK_D5_V16_reveal_bead',
    'LAK_D5_V16_sill_end_joint',
    'LAK_D5_V16_timber_weatherboard',
    'LAK_D5_V17_head_lining',
    'LAK_D5_V17_inner_sash_stop',
    'LAK_D5_V17_parting_groove',
    'LAK_D5_V17_sash_box_lining',
    'LAK_D5_V17_sill_apron',
    'LAK_D5_V17_sill_undercut',
    'LAK_NEXT_dormer_closed_cheeks',
    'LAK_NEXT_dormer_lower_aprons',
    'LAK_NEXT_dormer_roof_caps',
)
MATERIALS = {
    'stone': 'COW333_Portland_stone',
    'timber': 'COW333_cream_painted_timber',
    'glass': 'COW333_neutral_closed_glazing',
    'shadow': 'COW333_interior_shadow',
    'brick': 'LAK_V59_brick',
    'slate': 'LAK_NEXT_LAK13_slate',
    'iron': 'LAK13_metal',
}


class Facade:
    def __init__(self, edge):
        polygon = next(b['rings'][0] for b in read(SITE)['buildings'] if b['code']=='LAK')
        self.a, end = [Vector((*polygon[index],0)) for index in (edge,edge+1)]
        self.along = (end - self.a).normalized()
        self.out = Vector((-self.along.y,self.along.x,0))
        self.length = (end - self.a).length
        self.matrix = Matrix(((self.along.x,self.out.x,0,self.a.x),
                              (self.along.y,self.out.y,0,self.a.y),
                              (0,0,1,0),(0,0,0,1)))

    def point(self, u, d, z):
        return self.a + self.along*u + self.out*d + Vector((0,0,z))

    def local(self, point):
        delta = point-self.a
        return delta.dot(self.along), delta.dot(self.out), delta.z


def reclaim_unused_palette(g):
    for name, source in MATERIALS.items():
        previous = g.materials.get(name)
        if previous is not None and previous.users == 0:
            bpy.data.materials.remove(previous)
        g.materials[name] = bpy.data.materials[source]


def mesh_shape(g,family,material,outline,back,front):
    """A closed profile extruded from a plane in facade coordinates."""
    area=sum(x0*z1-x1*z0 for (x0,z0),(x1,z1) in zip(outline,outline[1:]+outline[:1]))
    if area < 0:
        outline=list(reversed(outline))
    n=len(outline)
    vertices=[(x,d,z) for d in (back,front) for x,z in outline]
    faces=[tuple(range(n)),tuple(reversed(range(n,n*2)))]
    faces.extend((i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n))
    g.add(family,material,vertices,faces)


def attach(g, facade):
    added=g.finish()
    for obj in added:
        if obj.data.materials[0].name == MATERIALS['brick']:
            uv = obj.data.uv_layers.active
            for face in obj.data.polygons:
                for index in face.loop_indices:
                    point = obj.data.vertices[obj.data.loops[index].vertex_index].co
                    u = point.x if abs(face.normal.y) >= abs(face.normal.x) else point.y
                    uv.data[index].uv = (u, point.z)
        obj.data.transform(facade.matrix)
        obj.data.update()
        obj['buildingCode']='LAK'
    return added


def ground_front(facade):
    assert abs(facade.length - 8.38369) < .001
    g=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    reclaim_unused_palette(g)
    windows=(.71,2.22,6.16,7.67)
    left, reveal_a, reveal_b, right=windows
    for x0,x1 in ((0.,left),(right,facade.length)):
        block(g,'stone_end_piers','stone',x0,x1,-.34,.145,0.,4.01)
        centre=(x0+x1)/2
        for z0,z1,depth,half in ((.055,.16,.211,.310),(.16,.27,.183,.267),
                                (3.64,3.80,.180,.240),(3.80,3.95,.230,.307)):
            block(g,'pilaster_profiles','stone',centre-half,centre+half,.08,depth,z0,z1)
        for offset in (-.09,0.,.09):
            u=centre+offset
            block(g,'pilaster_vertical_beads','stone',u-.017,u+.017,.146,.175,.29,3.62)
    for lo,hi,projection in ((3.91,4.12,.112),(4.12,4.25,.164),(4.25,4.40,.135),
                             (4.40,4.485,.219),(4.485,4.552,.166)):
        block(g,'continuous_stone_entablature','stone',0,facade.length,-.29,projection,lo,hi)
    for i in range(33):
        x=.22+i*.247
        block(g,'entablature_dentils','stone',x-.037,x+.037,.111,.172,4.357,4.416)
    # The flanking paired doors are in recesses and have separate toplights.
    for a,b in ((left,reveal_a-.12),(reveal_b+.12,right)):
        block(g,'stone_thresholds','stone',a,b,-.32,.196,-.004,.063)
        for x in (a,b):
            block(g,'entrance_jambs','timber',x-.048,x+.048,-.255,.045,.055,3.91)
        mid=(a+b)/2
        for l,r in ((a+.036,mid-.016),(mid+.016,b-.036)):
            block(g,'timber_door_lower_panels','timber',l,r,-.162,-.104,.070,1.10)
            block(g,'recessed_door_panels','stone',l+.083,r-.083,-.104,-.092,.197,.87)
            block(g,'door_water_rails','timber',l,r,-.171,-.043,1.083,1.17)
            for x in (l,r):
                block(g,'door_leaf_vertical_frame','timber',x-.027,x+.027,-.165,-.046,1.13,2.62)
            block(g,'clear_door_glazing','glass',l+.024,r-.024,-.169,-.148,1.135,2.56)
            block(g,'door_middle_rails','timber',l,r,-.168,-.062,1.90,1.954)
            g.box('door_pull_handles','iron',((l+r)/2+(r-l)*.26,-.035,1.013),(.027,.053,.237))
        block(g,'door_head_transoms','timber',a,b,-.183,.012,2.56,2.659)
        block(g,'above_door_glazing','glass',a+.028,b-.028,-.15,-.128,2.655,3.89)
        block(g,'above_door_mullion','timber',mid-.027,mid+.027,-.158,.012,2.655,3.91)
        block(g,'setback_entrance_interior','shadow',a,b,-.741,-.702,.063,3.91)
        block(g,'recessed_entrance_floor','stone',a,b,-.741,-.176,.022,.063)
    for x in (reveal_a-.058,reveal_b+.058):
        block(g,'window_side_posts','timber',x-.053,x+.053,-.335,.113,.045,3.93)

    stations=9
    path=[(reveal_a+(reveal_b-reveal_a)*i/stations,
           .027+.295*(1-(2*i/stations-1)**2)) for i in range(stations+1)]
    ribbon(g,'bowed_window_subbase','stone',path,-.64,.033,-.008,.235)
    ribbon(g,'bowed_window_glass','glass',path,-.022,-.004,.227,3.664)
    for z,width in ((.25,.076),(.68,.041),(1.06,.075),(1.49,.042),(1.91,.044),
                    (2.36,.077),(2.83,.048),(3.31,.052),(3.85,.083)):
        ribbon(g,'bowed_window_rails','timber',path,-.042,.054,z-width/2,width)
    for i,(u,d) in enumerate(path):
        left=path[max(0,i-1)]
        right=path[min(len(path)-1,i+1)]
        angle=math.atan2(right[1]-left[1],right[0]-left[0])
        g.box('bowed_window_mullions','timber',(u,d+.012,2.08),
              (.038 if 0<i<stations else .067,.101,3.64),angle)
    block(g,'recessed_window_backdrop','shadow',reveal_a,reveal_b,-.735,-.694,.18,3.93)
    return attach(g,facade)


def cornice_band(g, label, start, end, thickness, back, front, material='stone'):
    a,z0=start
    b,z1=end
    mesh_shape(g,label,material,[(a,z0),(b,z1),(b,z1+thickness),(a,z0+thickness)],back,front)


def roof_gable(facade):
    assert abs(facade.length-19.97838) < .001
    g=RoomGeometry(bpy.data.collections[COLLECTION],PREFIX)
    reclaim_unused_palette(g)
    centre=facade.length/2
    start,end=centre-4.42,centre+4.42
    eave,peak=15.42,18.42
    mesh_shape(g,'plaza_brick_pediment','brick',[(start,eave),(end,eave),(centre,peak)],-3.72,.298)
    for side in ((start,eave),(end,eave)):
        u,z=side
        a,b=sorted((side,(centre,peak)))
        for height,depth in ((.101,.432),(.062,.519),(.094,.470)):
            cornice_band(g,'raking_pediment_cornices',a,b,height,-3.73,depth)
            a,b=(a[0],a[1]+height),(b[0],b[1]+height)
        for i in range(12):
            ratio=(i+.43)/12.5
            x=u+(centre-u)*ratio
            y=z+(peak-z)*ratio
            block(g,'raking_pediment_dentils','stone',x-.045,x+.045,.271,.406,y-.098,y-.018)
    block(g,'pediment_lower_cornice','stone',start-.16,end+.16,-.39,.492,15.36,15.565)
    block(g,'pediment_dentil_bed','stone',start-.16,end+.16,.27,.437,15.19,15.34)
    for i in range(30):
        x=start+.12+i*.290
        block(g,'pediment_lower_dentils','stone',x-.047,x+.047,.295,.468,15.233,15.31)
    # The street photograph shows a stone escutcheon and flanking scroll-like relief.
    mesh_shape(g,'pediment_cartouche','stone',[
        (centre-.28,16.31),(centre+.28,16.31),(centre+.50,16.68),(centre+.47,17.39),
        (centre,17.69),(centre-.47,17.39),(centre-.50,16.68)],.304,.383)
    for sign in (-1,1):
        points=[(centre+sign*(.53+.159*i),.365,16.71-.154*i+.092*math.sin(i*1.20)) for i in range(10)]
        for a,b in zip(points,points[1:]):
            g.tube('plaza_pediment_scrolls','stone',a,b,.052)
    # Raised brick roof pavilion with a genuine arched recess in the plaza face.
    tc=centre-.18
    lo,hi=tc-1.41,tc+1.41
    body0,cap=16.38,20.38
    face,back=-2.23,-4.72
    for a,b in ((lo,tc-.437),(tc+.437,hi)):
        block(g,'brick_roof_pavilion','brick',a,b,back,face,body0,cap)
    block(g,'brick_roof_pavilion','brick',tc-.437,tc+.437,back,face,body0,18.45)
    block(g,'pavilion_window_back','shadow',tc-.437,tc+.437,back,face-.45,18.45,cap)
    points=[(tc+.437*math.cos(math.pi*i/18),19.34+.54*math.sin(math.pi*i/18)) for i in range(19)]
    for p,q in zip(points,points[1:]):
        mesh_shape(g,'brick_spandrel_over_pavilion_window','brick',[p,q,(q[0],cap),(p[0],cap)],face-.42,face)
    mesh_shape(g,'pavilion_arch_glazing','glass',[(tc-.437,18.45),(tc+.437,18.45)]+points,face-.15,face-.123)
    for p,q in zip(points,points[1:]):
        g.tube('pavilion_arch_pale_surround','stone',(p[0],face+.039,p[1]),(q[0],face+.039,q[1]),.055)
    for x in (tc-.43,tc+.43):
        block(g,'pavilion_arch_stone_jambs','stone',x-.054,x+.054,face-.094,face+.095,18.393,19.38)
    for x in (tc-.143,tc+.143):
        block(g,'pavilion_arch_mullions','timber',x-.018,x+.018,face-.148,face-.041,18.45,19.71)
    for z,w in ((18.76,.874),(19.087,.874),(19.34,.874),(19.58,.694)):
        block(g,'pavilion_arch_rails','timber',tc-w/2,tc+w/2,face-.144,face-.06,z-.022,z+.022)
    block(g,'pavilion_window_sill','stone',tc-.54,tc+.54,face-.075,face+.155,18.36,18.447)
    for inset,z0,z1 in ((.0,20.29,20.41),(-.102,20.41,20.51),(-.198,20.51,20.63)):
        block(g,'pavilion_stone_cornice','stone',lo+inset,hi-inset,back+inset,face-inset,z0,z1)
    block(g,'pavilion_slate_coping','slate',lo-.099,hi+.099,back-.105,face+.098,20.63,20.72)
    return attach(g,facade)


def trim_legacy(facade, source, shelf):
    """Hide only bounded legacy geometry, with every untouched face checked."""
    positions=[facade.local(source.matrix_world@v.co) for v in source.data.vertices]
    removed=set()
    for island in components(source):
        vertices=[positions[i] for i in island]
        x0,x1=min(p[0] for p in vertices),max(p[0] for p in vertices)
        centre=(x0+x1)/2
        if shelf:
            keep_cut=(0.001 < centre < facade.length-.001 and abs(x1-x0-facade.length)<.039
                      and all(-.36<p[1]<.39 and 4.14<p[2]<4.52 for p in vertices))
        else:
            targets=(facade.length*.375,facade.length*.625)
            keep_cut=(any(abs(centre-target)<.68 for target in targets)
                      and all(-5.5 < p[1] < .25 and 15.61<p[2]<17.06 for p in vertices))
        if keep_cut:
            removed.update(island)
    assert 0<len(removed)<len(positions), (source.name,len(removed))
    prior=face_records(source)
    intact=Counter(data for face,data in zip(source.data.polygons,prior,strict=True)
                   if set(face.vertices).isdisjoint(removed))
    new=source.copy()
    new.data=source.data.copy()
    new.name=new.data.name=PREFIX+'retained_'+source.name
    new['originalObject']=source.name
    new['webGeometrySource']=geometry_policy_name(source)
    bm=bmesh.new()
    bm.from_mesh(new.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm,geom=[bm.verts[i] for i in removed],context='VERTS')
    bm.to_mesh(new.data)
    bm.free()
    bpy.data.collections[COLLECTION].objects.link(new)
    assert Counter(face_records(new))==intact,source.name
    return new


def surface_tree(objects):
    vertices,faces,roles=[],[],[]
    for obj in objects:
        start=len(vertices)
        vertices.extend(obj.matrix_world@v.co for v in obj.data.vertices)
        for face in obj.data.polygons:
            faces.append(tuple(start+i for i in face.vertices))
            names=obj.data.materials
            roles.append((obj.name,names[face.material_index].name if names else ''))
    return BVHTree.FromPolygons(vertices,faces),roles


def orient_slate_surface(source):
    """Keep the slate coordinates and UVs, correcting inverted open roof faces."""
    replacement = source.copy()
    replacement.data = source.data.copy()
    replacement.name = replacement.data.name = PREFIX + 'retained_' + source.name
    replacement['originalObject'] = source.name
    replacement['webGeometrySource'] = geometry_policy_name(source)
    bm = bmesh.new()
    bm.from_mesh(replacement.data)
    inverted = [face for face in bm.faces if face.normal.z < -.20]
    assert inverted
    bmesh.ops.reverse_faces(bm, faces=inverted)
    bm.to_mesh(replacement.data)
    bm.free()
    bpy.data.collections[COLLECTION].objects.link(replacement)
    return replacement


def close_removed_dormer_openings(facade):
    """Put back the original slate plane where the old dormers were cut out."""
    historical = bpy.data.objects['LAK_D5_hipped_slate_roof']
    face = historical.data.polygons[1]
    original = [facade.local(historical.matrix_world @ historical.data.vertices[i].co)
                for i in face.vertices]
    _, limit, upper = original[-1]
    assert abs(original[0][2] - 15.72) < 1e-5 and limit < -.6 and upper > 16.95
    slope = (upper - original[0][2]) / limit
    rear = (16.95 - original[0][2]) / slope
    vertices, faces = [], []
    for centre in (facade.length*.375, facade.length*.625):
        i = len(vertices)
        for x, depth in ((centre-.49, rear), (centre+.49, rear), (centre+.49, 0), (centre-.49, 0)):
            vertices.append(facade.point(x, depth, original[0][2]+slope*depth))
        faces.append((i, i+1, i+2, i+3))
    name = PREFIX + 'slate_dormer_infill'
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(bpy.data.materials[MATERIALS['slate']])
    mesh.update()
    assert all(face.normal.z > .2 for face in mesh.polygons)
    uv = mesh.uv_layers.new(name='SurfaceUV')
    for loop in mesh.loops:
        x, d, z = facade.local(vertices[loop.vertex_index])
        uv.data[loop.index].uv = (x, math.copysign(math.hypot(d, z - 15.72), d))
    obj = bpy.data.objects.new(name, mesh)
    bpy.data.collections[COLLECTION].objects.link(obj)
    return obj


def verify_fit():
    visible=[obj for obj in bpy.data.collections[COLLECTION].objects if obj.type=='MESH' and not obj.hide_render]
    scene,roles=surface_tree(visible)
    street,plaza=Facade(0),Facade(1)
    glas=[]
    for i in range(9):
        x=2.22+.5*(6.16-2.22)/9+i*(6.16-2.22)/9
        for z in (.51,.93,1.28,1.68,2.13,2.65,3.11,3.57):
            hit,_,idx,_=scene.ray_cast(street.point(x,1.4,z),-street.out,2.1)
            assert idx is not None and roles[idx]==(PREFIX+'bowed_window_glass',MATERIALS['glass']), (x,z,roles[idx] if idx is not None else None)
            glas.append(street.local(hit)[1])
    for a,b in ((.71,2.10),(6.28,7.67)):
        for portion in (.26,.74):
            u=a+(b-a)*portion
            for z in (1.36,2.19,2.93,3.37):
                _,_,idx,_=scene.ray_cast(street.point(u,1.4,z),-street.out,2.1)
                assert idx is not None and roles[idx][1]==MATERIALS['glass'], (u,z,roles[idx] if idx is not None else None)
    # The pediment is open three-dimensional construction, with roof support
    # covering the two openings displaced by the photo-supported pavilion.
    roof_supports=0
    for t in (plaza.length*.375,plaza.length*.625):
        for x in (t-.46,t-.23,t,t+.23,t+.46):
            for depth in (-.04,-.31,-.62,-.92,-1.24,-1.67,-2.21):
                hit,normal,index,_=scene.ray_cast(plaza.point(x,depth,22),(0,0,-1),8)
                assert hit is not None and normal.z>.20 and hit.z>=15.34, (x,depth,hit,normal,roles[index] if hit is not None else None)
                roof_supports+=1
    tower_x=plaza.length/2-.18
    _,_,idx,_=scene.ray_cast(plaza.point(tower_x,1.5,19.2),-plaza.out,4.4)
    assert idx is not None and roles[idx][0]==PREFIX+'pavilion_arch_glazing', roles[idx] if idx is not None else None
    assert all(bpy.data.objects[name].hide_render for name in (*GROUND_ORIGINALS,GROUND_CORNICE,*DORMER_ORIGINALS,SLATE_ROOF))
    added=[obj for obj in visible if obj.name.startswith(PREFIX) and not obj.get('originalObject')]
    for obj in added:
        obj.data.calc_loop_triangles()
    triangles=sum(len(obj.data.loop_triangles) for obj in added)
    assert triangles<4600, triangles
    return {'mainStreetMetres':round(street.length,5),'pairedDoors':2,'shopGlazingRays':len(glas)+16,
            'maxBowProjectionMetres':round(max(glas),5),'plazaGableSpanMetres':8.84,'pavilionTopMetres':20.72,
            'roofSupportRays':roof_supports,'triangles':triangles,'newTextures':0}


def gallery():
    views=[]
    def web(p):
        return [p.x,p.z,-p.y]
    for edge,name,label,eye,centre,fov in (
        (0,'lakatos-portugal-office-front','Lakatos首层木门及凸窗',(5.96,12.15,3.38),(4.17,.0,2.78),32),
        (1,'lakatos-plaza-gable','Lakatos广场侧石山花与砖塔',(13.5,25.5,17.6),(10.0,-.62,13.7),36),
    ):
        facade=Facade(edge)
        views.append({'code':'LAK','name':name,'label':label,'context':True,
                      'view':{'position':web(facade.point(*eye)),'target':web(facade.point(*centre)),'fov':fov}})
    return views


def build():
    assert sha(BASE)==BASE_SHA and not COMPONENT.exists()
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    archived=(*GROUND_ORIGINALS,GROUND_CORNICE,*DORMER_ORIGINALS,SLATE_ROOF)
    originals={name:object_fingerprint(bpy.data.objects[name]) for name in archived}
    added=[trim_legacy(Facade(0),bpy.data.objects[GROUND_CORNICE],True)]
    added.extend(trim_legacy(Facade(1),bpy.data.objects[name],False) for name in DORMER_ORIGINALS)
    added.append(orient_slate_surface(bpy.data.objects[SLATE_ROOF]))
    added.append(close_removed_dormer_openings(Facade(1)))
    added.extend(ground_front(Facade(0)))
    added.extend(roof_gable(Facade(1)))
    for name in archived:
        obj=bpy.data.objects[name]
        obj.hide_render=True
        set_layer_hidden(obj,True)
        assert object_fingerprint(obj)==originals[name]
    bpy.context.view_layer.update()
    fit=verify_fit()
    OUT.mkdir(parents=True,exist_ok=True)
    bpy.data.libraries.write(str(COMPONENT),set(added),fake_user=True,compress=True)
    evidence=read(DATA)
    write(OUT/'audit.json',{
        'version':334,'building':'LAK','destinationCollection':COLLECTION,'baselineSha256':BASE_SHA,
        'componentPath':str(COMPONENT.relative_to(ROOT)),'componentSha256':sha(COMPONENT),
        'addedObjects':[obj.name for obj in added],'archivedObjects':list(archived),'changedObjects':[],
        'addedFingerprints':{obj.name:object_fingerprint(obj) for obj in added},
        'replacementMaterialBindings':{obj.name:list(obj.data.materials.keys()) for obj in added},
        'newMaterialGraphs':{},'reusedMaterialGraphs':{mat.name:material_fingerprint(mat) for obj in added for mat in obj.data.materials},
        'sourceHashes':{str(path.relative_to(ROOT)):sha(path) for path in
                        [Path(__file__),DATA,SITE,*(ROOT/ref['path'] for ref in evidence['references'] if 'path' in ref)]},
        'sources':evidence['references'],'limitations':evidence['limitations'],'scope':evidence['scope'],
        'fit':fit,'gallerySuggestions':gallery(),
    })
    print('LAK334_FRONTAGES_BUILT',fit,flush=True)


def review():
    audit=read(OUT/'audit.json')
    assert sha(BASE)==BASE_SHA and sha(COMPONENT)==audit['componentSha256']
    assert all(sha(ROOT/path)==digest for path,digest in audit['sourceHashes'].items())
    bpy.ops.wm.open_mainfile(filepath=str(BASE),load_ui=False)
    update_scene()
    plot=bpy.data.collections[COLLECTION]
    baseline={obj.name:object_fingerprint(obj) for obj in plot.all_objects}
    scene=bpy.data.scenes.new(PREFIX+'review')
    scene.collection.children.link(plot)
    scene.collection.children.link(bpy.data.collections['COW_EXTERIOR'])
    bpy.context.window.scene=scene
    scene.world=bpy.data.worlds.new(PREFIX+'daylight')
    scene.world.use_nodes=True
    sky=scene.world.node_tree.nodes['Background']
    sky.inputs[0].default_value,sky.inputs[1].default_value=(.75,.83,.95,1),.63
    sun=bpy.data.objects.new(PREFIX+'sun',bpy.data.lights.new(PREFIX+'sun','SUN'))
    scene.collection.objects.link(sun)
    sun.data.energy,sun.data.angle=1.85,.18
    sun.rotation_euler=Vector((.31,-.65,-.77)).to_track_quat('-Z','Y').to_euler()
    camera=bpy.data.objects.new(PREFIX+'camera',bpy.data.cameras.new(PREFIX+'camera'))
    scene.collection.objects.link(camera)
    scene.camera,camera.data.sensor_fit=camera,'VERTICAL'
    scene.render.engine='CYCLES'
    scene.cycles.samples,scene.cycles.use_denoising=10,True
    scene.render.resolution_x,scene.render.resolution_y=1060,800
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'

    def native(point):
        return Vector((point[0],-point[2],point[1]))

    views={}
    def render(preset,name):
        view=preset['view']
        camera.location=native(view['position'])
        camera.rotation_euler=(native(view['target'])-camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.angle_y=math.radians(view['fov'])
        path=OUT/(name+'.png')
        scene.render.filepath=str(path)
        bpy.ops.render.render(write_still=True,scene=scene.name)
        views[str(path.relative_to(ROOT))]=sha(path)

    presets=audit['gallerySuggestions']
    for preset in presets:
        render(preset,'before-'+preset['name'])
    with bpy.data.libraries.load(str(COMPONENT)) as (library, incoming):
        assert set(library.objects)==set(audit['addedObjects'])
        incoming.objects=audit['addedObjects']
    for obj in incoming.objects:
        for i,name in enumerate(audit['replacementMaterialBindings'][obj.name]):
            obj.data.materials[i]=bpy.data.materials[name]
        plot.objects.link(obj)
        assert object_fingerprint(obj)==audit['addedFingerprints'][obj.name]
    for name in audit['archivedObjects']:
        bpy.data.objects[name].hide_render=True
        set_layer_hidden(bpy.data.objects[name],True)
    bpy.context.view_layer.update()
    assert verify_fit()==audit['fit']
    assert all(object_fingerprint(bpy.data.objects[name])==digest for name,digest in baseline.items())
    for preset in presets:
        render(preset,preset['name'])
    write(OUT/'fresh-process-verification.json',{
        'status':PROOF_STATUS,'freshBlenderProcess':True,'baselineSha256':BASE_SHA,
        'componentSha256':audit['componentSha256'],'fit':audit['fit'],'views':views,
        'gallerySuggestions':presets,
    })
    print('LAK334_FRONTAGES_REOPENED',flush=True)


if __name__=='__main__':
    build()
